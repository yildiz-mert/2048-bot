# Phase 3 Lab Note: Heuristic Evaluation and the Greedy `lookahead-1` Bot

## What we built

Three new modules in `src/bots/`.

- `heuristics.py`: `evaluate(board, weights)`, a weighted sum of four terms, and the frozen dataclass `Weights(empty, monotonicity, smoothness, corner)`. A weight of 0 skips its term completely (Phase 6 ablation builds on this). `DEFAULT_WEIGHTS` holds the starting weights.
- `lookahead_bot.py`: `LookaheadBot(depth, weights=DEFAULT_WEIGHTS)` with name `lookahead-{depth}`. Only depth 1 works now. Depth < 1 raises `ValueError`; depth >= 2 raises `NotImplementedError` until Phase 4 adds expectimax in `_search`.
- `registry.py`: `make_bot(name, seed=None)` and `BOT_NAMES = ("random", "corner", "lookahead-1")`. `seed` only matters for `random` (default seed 0); the other bots are deterministic.

## Algorithm and why

**Heuristic.** All terms work on tile exponents `r` (0 = empty, 1 = tile 2, 2 = tile 4, ...), not on tile values. Raw values would let one large tile dominate the sum.
`evaluate = empty * empty_cells - monotonicity * mono - smoothness * smooth + corner * corner`.

1. Empty: number of empty cells (+).
2. Monotonicity: for each row and column, `left = sum max(0, r[i-1]^4 - r[i]^4)` and `right = sum max(0, r[i]^4 - r[i-1]^4)` over the three neighbour pairs. The row penalty is `min(left, right)`, so a row that is monotone in either direction costs 0. Empty cells count as rank 0. The penalty is subtracted.
3. Smoothness: the sum of `|r_a - r_b|` over neighbouring non-empty cells, skipping empty cells in between. The penalty is subtracted.
4. Corner: 1 if a tile with the maximum exponent sits in any of the four corners, else 0 (+).

**Speed.** Empty, monotonicity, smoothness and the row maximum (used by the corner term) are precomputed once at import over all 65,536 rows, like the Phase 1 move tables. A board evaluation sums the four row lookups; the column terms use the same tables on the transposed board. The corner term takes the max of the four row maxima, then checks the four corner nibbles.

**Why greedy first.** `lookahead-1` looks at one own move: for each legal move it evaluates the board after the move, without a spawn, and picks the best. Ties are broken deterministically in the order DOWN, LEFT, RIGHT, UP (first wins, strict comparison), the same order as CornerBot. Only legal moves are evaluated, so a move that changes nothing can never win. It is the cheapest bot that uses the heuristic, and it is the depth-1 case of the Phase 4 expectimax bots.

**Weights and where they come from** (`DEFAULT_WEIGHTS`, `research/notes.md`):

| Term | Weight | Provenance |
|---|---|---|
| empty | 270 | nneonneo/2048-ai (`EMPTY_WEIGHT`) |
| monotonicity | 47, power 4 | nneonneo/2048-ai (`MONOTONICITY_WEIGHT`, `MONOTONICITY_POWER`) |
| smoothness | 30 | Unsourced starting guess, to be tuned |
| corner | 2000 | Unsourced starting guess, to be tuned |

nneonneo's code has no smoothness or corner term, so those two weights are my guesses, sized by the researcher to be "comparable to a handful of empty cells" (corner) and by analogy (smoothness). The research note proposes tuning grids {0, 10, 30, 100} for smoothness and {0, 500, 2000, 5000} for corner. Nothing is tuned yet.

## Tests

193 tests pass in total, 74 of them new in Phase 3 (counts from `pytest`, not from a file in `results/`). They cover each term on hand-built boards, the table-based `evaluate` against a naive grid-based computation on 10,000 random boards, exact removal of a term at weight 0, `lookahead-1` (only legal moves, picks the best-evaluated move, deterministic, tie-break order), and the registry names.

## Results

Sources: `results/eval_benchmark.csv`, `results/phase3_smoke_games.csv`, `results/phase3_smoke_summary.csv`.

### Evaluation speed

`results/eval_benchmark.csv`: median of 5 repeats, 2,000 boards per repeat taken from a pool of 3,329 boards, seed 20240601, Python 3.12.7, 2026-12-05.

| Function | Median us per call | Calls per second |
|---|---|---|
| `empty_term` | 0.192 | 5,202,684 |
| `monotonicity_term` | 0.812 | 1,231,116 |
| `smoothness_term` | 0.794 | 1,258,918 |
| `corner_term` | 0.464 | 2,152,950 |
| `evaluate` (all four terms) | 2.558 | 390,930 |
| `LookaheadBot(1).choose_move` | 15.159 | 65,967 |

A whole `lookahead-1` move costs about 15 us, far below the 100 ms budget. The four terms alone add up to 2.262 us (0.192 + 0.812 + 0.794 + 0.464, my sum), so about 0.3 us of the 2.558 us in `evaluate` is call overhead. One `choose_move` costs roughly six `evaluate` calls (15.159 / 2.558 = 5.9), which fits up to four moves to evaluate plus `legal_moves` and `move` calls.

### Smoke games (10 games per bot, seeds 0-9; NOT the Phase 5 experiment)

`results/phase3_smoke_summary.csv` (per-game rows in `results/phase3_smoke_games.csv`). Ten games per bot are too few for reach rates or reliable comparisons; the 100-game experiment is Phase 5.

| Bot | Mean score | Median score | Std score | Max score | Mean ms/move | Max ms/move | Games with max tile 256 / 512 / 1024+ | Reached 2048 |
|---|---|---|---|---|---|---|---|---|
| random | 919.6 | 868.0 | 319.4 | 1500 | 0.00158 | 0.00596 | 0 / 0 / 0 | 0 |
| corner | 2638.8 | 2772.0 | 1512.4 | 6036 | 0.00156 | 0.00513 | 5 / 1 / 0 | 0 |
| lookahead-1 | 4678.0 | 4872.0 | 1846.7 | 7708 | 0.01601 | 0.05458 | 3 / 5 / 0 | 0 |

From the per-game CSV, max tiles below 256 (the summary CSV has no column for them):
- random: 128 in seeds 0, 1, 2, 5, 8; 64 in seeds 3, 4, 6, 7, 9.
- corner: 128 in seeds 4, 5, 9; 64 in seed 3.
- lookahead-1: 128 in seeds 2 and 3.

`lookahead-1` mean score is 5.09x random and 1.77x corner (4678.0 / 919.6 and 4678.0 / 2638.8, my division). Its game lengths range from 167 to 542 moves (mean 354.5, computed from the `moves` column of the games CSV).

## Surprises

- High variance. `lookahead-1` ends at 128 in seeds 2 and 3 (scores 1872 and 1660, 188 and 167 moves) but at 512 in five other games. Its score standard deviation is 1846.7 on a mean of 4678.0. Some of its games are worse than the best corner games (corner seed 6: 6036 points, tile 512, 427 moves; `lookahead-1` seed 2: 1872).
- No 1024 or 2048 in 10 games for any bot. The research note expected a greedy bot to stall at 256-1024 (qualitative, unsourced), and 5 of 10 games ending at 512 is consistent with that.
- The corner weight looks small next to the monotonicity penalties. I checked this against the formulas. The row penalty is `47 * min(left, right)` with `r^4` differences. For a lone tile of exponent `r` strictly inside a line (not at either end), with empty cells on both sides, left and right both equal `r^4`, so the penalty is `47 * r^4`. At either end of a line the penalty is 0. That is 752 for a 4 (r=2), 3,807 for an 8 (r=3), 12,032 for a 16 (r=4) and 308,367 for a 512 (r=9), against a fixed corner bonus of 2000. So from a tile of 8 upward, a lone tile strictly inside one line costs more than the whole corner bonus. A tile in the middle of the board is penalised in both its row and its column. A large tile on an edge but not in a corner is at the end of its perpendicular line (penalty 0 there) but strictly inside the line along the edge, so it is still penalised along that edge. Only in a corner is it at the end of both lines. So monotonicity already pushes large tiles toward corners. This suggests the corner term mostly matters as a tie-breaker between boards with equal monotonicity and may be close to redundant. That is an inference from the formulas, not tested: no ablation has been run.
- The summary CSV has `n_max_tile_*` columns only from 256 up, so it cannot show how many games ended at 128 or 64. The per-game CSV was needed for that.

## Open questions

- Weight tuning: smoothness 30 and corner 2000 are untuned guesses. The empty and monotonicity weights were tuned by nneonneo for a different, deeper search (expectimax with more terms), so they may not be optimal for this four-term version either.
- Do smoothness and corner help at all? Phase 6 ablation (weight 0 per term) should answer this, and should test the claim above that the corner term is nearly redundant given monotonicity.
- How much will expectimax add in Phase 4? `lookahead-1` cannot see spawns or traps, so `lookahead-2` and `lookahead-3` should improve the 2048 reach rate (goal 1), which is currently 0 of 10 for every bot.
- Is the 15 us per move enough room for depth 3 or deeper? A depth-d expectimax multiplies the node count by roughly (4 moves x empty cells x 2 tile values) per level, so this must be measured in Phase 4.
- The summary CSV should also carry max-tile counts below 256 (or a full max-tile histogram) for the Phase 5 experiment.
- Ten games are too few to compare the bots. Phase 5 uses 100 games per bot.
