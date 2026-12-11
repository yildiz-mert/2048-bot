# Research notes

## Phase 3 – heuristic weights

Goal: a per-row lookup-table evaluation with four terms (empty cells, monotonicity, smoothness, max tile in corner), used first by greedy `lookahead-1`.

### Sources consulted
- nneonneo, "2048-ai", `2048.cpp` (`init_tables`, heuristic constants): https://github.com/nneonneo/2048-ai/blob/master/2048.cpp
  Constants (fetched): LOST_PENALTY=200000, MONOTONICITY_POWER=4, MONOTONICITY_WEIGHT=47, SUM_POWER=3.5, SUM_WEIGHT=11, MERGES_WEIGHT=700, EMPTY_WEIGHT=270.
  Structure (fetched summary; the exact loop below is from my reading of that file, recheck against source if bit-exact parity matters): row score = LOST_PENALTY + EMPTY_WEIGHT*empty + MERGES_WEIGHT*merges - MONO_WEIGHT*min(left,right) - SUM_WEIGHT*sum(rank^3.5). Ranks are the 4-bit exponents (not tile values). Monotonicity penalties are summed over adjacent pairs as |rank_a^4 - rank_b^4|, left and right accumulated separately, min taken. Board score = sum of row scores over rows and transposed columns.
- ovolve, "2048-AI", `js/ai.js` and `js/grid.js`: https://github.com/ovolve/2048-AI
  eval = 0.1*smoothness + 1.0*monotonicity2 + 2.7*ln(emptyCells) + 1.0*maxValue (log2 of max tile). (Fetched.) `smoothness()`: for each occupied cell, compare log2(value) with the nearest occupied tile to the right and below (skipping empties), subtract abs difference. `monotonicity2()`: for each row/column, walk non-empty cells using log2 values, accumulate decrease and increase totals, return max(up,down)+max(left,right) (all values <= 0). 
- Stack Overflow answer by ovolve (design rationale: monotonicity, smoothness, free tiles, corner/snake): https://stackoverflow.com/questions/22342854/what-is-the-optimal-algorithm-for-the-game-2048
- Not read in full here (use if wanting n-tuple / TD later): Szubert & Jaśkowski, "Temporal Difference Learning of N-Tuple Networks for the Game 2048" (2014), https://www.cs.put.poznan.pl/mszubert/pub/szubert2014cig.pdf

### Recommended term definitions (all on tile EXPONENTS r = log2(tile), 0 for empty)
Use exponents, not raw values, in every term. Both reference implementations do. Raw values make the tile 2048 dominate everything and break the scale.

Per row (4 ranks r0..r3), table indexed by the 16-bit row; board eval = sum over 4 rows + 4 columns (transposed), plus the board-level corner term.

1. Empty: `empty = count(r_i == 0)`. Score `+W_EMPTY * empty`. (ovolve uses ln(empty) board-wide, which is concave; per-row linear sum is the nneonneo style and is what a row table can express. Linear is fine.)
2. Monotonicity: `left = sum_{i=1..3} max(0, r_{i-1}^P - r_i^P)`, `right = sum_{i=1..3} max(0, r_i^P - r_{i-1}^P)`; penalty `= min(left, right)`; score `-W_MONO * penalty`, P = 4 (nneonneo). Empty cells have rank 0 and are included (nneonneo does this). Penalty is 0 for a perfectly monotone row.
3. Smoothness: per row, over adjacent pairs of non-empty cells (skip empty cells, as ovolve): `rough = sum |r_a - r_b|`, score `-W_SMOOTH * rough`. Linear exponent difference, not power. Row+column sums count each adjacent pair once (rows give horizontal pairs, columns vertical pairs), matching ovolve's right/down scan except that ovolve's scan bridges gaps and so does this version when empties are skipped.
4. Corner (board level, not in the table): `corner = 1 if max tile is in any of the 4 corners else 0` (ties: any max-valued tile in a corner counts). Score `+W_CORNER * corner`. Optional graded variant (my inference, not sourced): `W_CORNER * max_rank` when in corner, 0 otherwise, so the bonus scales with progress, like ovolve's `+1.0*log2(max)` term.

Optional fifth term that nneonneo uses and that is cheap in the table: merges (adjacent equal ranks), and a sum penalty `-W_SUM * sum r^3.5`. Not required by the spec; mention to the commander only.

### Proposed starting weights (scaling is tied to the definitions above)
Direct port of nneonneo scale, restricted to the four requested terms:
- W_EMPTY = 270 (per empty cell)
- W_MONO = 47, P = 4 (penalty is rank^4 differences; e.g. a row 1,2,3,... small, a row with rank 10 next to rank 0 costs 10^4=10000*47)
- W_SMOOTH = 0 to start in the table is not recommended; choose W_SMOOTH = 30 (my inference: nneonneo has no smoothness term, but its sum-penalty and merges terms play a related role; ovolve's smooth:mono ratio is 0.1 on a linear/linear scale, which does not transfer to a rank^4 monotonicity). Tune in {0, 10, 30, 100}.
- W_CORNER = 2000 flat (my inference; sized to be comparable to a handful of empty cells and much smaller than a monotonicity violation on big tiles). Tune in {0, 500, 2000, 5000}.
- Constant offset (LOST_PENALTY) is irrelevant for argmax in a single-ply search; keep it only if mixing with a game-over penalty in deeper search (there, nneonneo returns 200000-style penalty for dead boards).

Alternative ovolve-scale set (use if the coder prefers float, board-level scoring): smooth 0.1 (on sum |log2 diff|), mono 1.0 (linear log2 diff, max-of-directions variant), ln(empty) 2.7, log2(max) 1.0. Do not mix scales between the two sets.

Tuning advice (my inference): after the first working version, run a coordinate search over each weight by factors of 2 with fixed seeds, 200+ games per setting, measuring the 2048 reach rate for lookahead-1/2/3 (project goal #1).

### Pitfalls for greedy lookahead-1 (my inference unless noted)
- No spawn is simulated, so board after move has more empties than the real next board by one tile; fine for ranking moves, since all candidates are equally biased.
- Illegal moves (board unchanged) must be excluded before evaluating; otherwise a stuck move can score highest, because no new tile reduces empties. Never evaluate a move that does not change the board.
- Game-over states: if the only legal move leads to a dead board it cannot be known without spawn; greedy cannot see traps. Expect much weaker results than depth 2-3 and a low 2048 rate; greedy with monotonicity heuristics typically stalls at 256-1024 (qualitative expectation, not sourced).
- Ties are common (many moves with the same score). Break ties deterministically or with the seeded RNG; always picking the first direction biases toward a fixed direction and is a known cause of poor play. Prefer a fixed preference order (e.g. left, down, right, up, avoiding up) or seeded random.
- Corner term alone gives a flat gradient (0/1). Use it as tie-breaker-sized magnitude relative to mono, not larger than a big monotonicity violation, else the bot refuses merges that move the max tile out of the corner and gets stuck.
- Empty term with greedy encourages merging greedily; with the mono penalty at rank^4 the penalty for large ranks dominates, which is what drives snake-like structure.
- Use float or int64 consistently; the table values with 47*10^4 per pair fit int32 but sums may not; use float32/float64 or int64.
- Precompute row tables for both the row and the reversed row is NOT needed for eval since min(left,right) is symmetric; the same table serves rows and (transposed) columns.

## Phase 4 – Expectimax search notes

Main source: nneonneo, "2048-ai", `2048.cpp` (fetched this session): https://github.com/nneonneo/2048-ai/blob/master/2048.cpp
Items marked (UNSOURCED) are my own inference or memory, not verified.

1. Transposition table (TT)
- Key is the packed 64-bit board only. The entry stores `depth` and the heuristic value. It is read and written only while `curdepth < CACHE_DEPTH_LIMIT` (15), and a hit is used only if `entry.depth <= state.curdepth` (the entry was searched at least as deep as now). So the depth is a validity check, not part of the key (nneonneo, 2048.cpp).
- Our case, exact fixed-depth search (UNSOURCED): the same board can be reached at equal remaining depth through different move orders, so key = (board, remaining depth) is correct and simple; caching only the chance-node value (board after a move, before the spawn) gives most of the benefit, because that is where move orders merge.
- Scope: nneonneo keeps the table per top-level move search (my recollection that it is cleared per call; UNSOURCED, check `score_toplevel_move`). A persistent table across moves would hit rarely at depth 2-3 and grow without bound in Python (UNSOURCED); per-move dict is the safe choice.
- Gain: the repo does not quantify it. Expect a modest win at depth 2-3 because few transpositions exist at that depth (UNSOURCED); measure hit rate and time with and without before keeping it, since a Python dict lookup on a 64-bit int costs about as much as a few row-table lookups.

2. Probability pruning (NOT used in Phase 4; record for later)
- nneonneo: `CPROB_THRESH_BASE = 0.0001`. In `score_tilechoose_node` the search returns the heuristic when `cprob < CPROB_THRESH_BASE` or `curdepth >= depth_limit`. `cprob` is multiplied at each spawn by 1/(empty cells) and by 0.9 (a 2) or 0.1 (a 4). Depth limit is `max(3, count_distinct_tiles(board) - 2)`, i.e. dynamic depth (nneonneo, 2048.cpp).
- This makes the search approximate: unlikely branches (for example a 4 spawn in a crowded board) are cut and replaced by a static estimate, so the result can differ from exact expectimax and leaves are evaluated at different depths (inference from the code above). Our exact lookahead-N bots must not use it, to keep the depth comparison clean.

3. Dead boards / game-over value
- nneonneo has no explicit game-over check in scoring: `score_move_node` starts `best = 0.0f` and raises it only for moves that change the board, so a dead board scores 0. Live boards score high because every row adds `SCORE_LOST_PENALTY = 200000` (8 line sums, about 1.6e6 baseline), so 0 is effectively the minimum (nneonneo, 2048.cpp; the "8 lines" arithmetic is mine).
- GAME_OVER_VALUE = -1e9 is reasonable: it is finite (no inf/nan in averages), far below any evaluate value, and with probability weighting it makes the search minimize death probability first, which matches goal #1 (reach rate). Same idea as nneonneo's floor at 0.
- Risks (UNSOURCED, my inference): (a) magnitude: if evaluate scale is ever raised toward 1e9, dead boards stop dominating; assert |evaluate| << 1e9. (b) With floats, p*1e9 terms swamp small heuristic differences between non-dying moves when p is tiny but non-zero; this is intended but can make play erratic when all moves carry some death risk. (c) If every move is lost, all values are about equal and the choice is arbitrary; optionally make the value depth-aware (for example -1e9 + remaining depth, so later death is preferred). (d) Use the same constant for "no legal move at the root"; the root must never return an illegal move.
- Evaluate may be negative here, so never use 0 as the "no value yet" initial best; start from -inf or the first legal move.

4. Pure-Python speed tips (all UNSOURCED, from general CPython practice; benchmark each)
- Keep the board as one Python int (64-bit) and use 65536-entry list tables for row moves (nneonneo's tables are the model: 65536 entries per table, move tables store the XOR delta `oldrow ^ newrow`, from 2048.cpp). Lists indexed by int are faster than dicts.
- Extract rows with shifts and `& 0xFFFF`; keep a precomputed transposed-board function using bit tricks rather than loops.
- Enumerate empty cells with a precomputed per-row table of empty positions, or by scanning nibbles of the board int; avoid creating Board objects inside the search.
- Bind tables and functions to local variables (or default args) in the hot function, avoid attribute lookups and closures; avoid recursion overhead by unrolling the last ply (depth 1 evaluation inline).
- Skip illegal moves cheaply: `new == board` means illegal; do this before the chance node.
- Chance node: average over empty cells with weights 0.9/0.1, using `sum / n_empty`; precompute `0.9/n` and `0.1/n` per n.
- Check the 100 ms budget at the worst case (crowded and late-game boards have fewer empties, but the early board with many empties is the widest chance node). Depth 3 in pure Python is likely the limit (UNSOURCED estimate); measure.
