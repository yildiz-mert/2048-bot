# How much does looking ahead help in 2048?

## Abstract

I compare five 2048 bots on 100 games each (seeds 0-99): a random bot, a corner-priority bot, and exact expectimax bots that look 1, 2 and 3 of their own moves ahead. `lookahead-3` reaches 2048 in 91 of 100 games (Wilson 95% CI 0.838-0.952) with a mean score of 46,675. `lookahead-2` reaches it in 61 (0.512-0.700) with 25,294. `random`, `corner` and `lookahead-1` never do. All bots stay under the 100 ms budget: `lookahead-3` averages 6.57 ms per move and its slowest move took 61.3 ms. A leave-one-out ablation of the heuristic shows that the monotonicity term carries the result, and that the corner term is nearly redundant.

## The question

The measures, in order of priority: the rate of reaching the 2048 tile, the average score, the maximum tile, and the time per move, which must stay under 100 ms (as a mean). The bots are:

- `random`: a uniformly random legal move.
- `corner`: the first legal move in the order DOWN, LEFT, RIGHT, UP, which tends to keep the large tiles in one corner.
- `lookahead-1`, `lookahead-2`, `lookahead-3`: search over 1, 2 and 3 of their own moves, with a heuristic board score at the end.

The main question is how much each extra level of lookahead helps, and what it costs in time.

## The math behind the lookahead

This section is for a reader who knows 2048 but not expectimax. Everything here is checked against `src/bots/lookahead_bot.py` and `src/bots/heuristics.py`.

### What "depth" means here

A depth-d bot looks at d of its own moves. Between two own moves there is a chance node: the random tile spawn. After its last own move, the board is scored by a heuristic H, with no further spawn. The merge points of a move are not part of the search value, and there is no pruning. Other 2048 programs sometimes count depth in plies (every move and every spawn counts), so these names are not directly comparable to depths quoted elsewhere.

| Bot | Own moves | Chance (spawn) layers | Plies |
|---|---|---|---|
| `lookahead-1` | 1 | 0 | 1 (greedy) |
| `lookahead-2` | 2 | 1 | 3 |
| `lookahead-3` | 3 | 2 | 5 |

### Notation

- $`s`$ is a board.
- $`A(s)`$ is the set of directions that change the board (the legal moves).
- $`T(s,a)`$ is the board after sliding in direction $`a`$, before the new tile appears.
- $`E(s)`$ is the set of empty cells.
- $`s + v@c`$ is the board $`s`$ with a tile of value $`v`$ placed in cell $`c`$.

### The root decision

```math
a^* = \underset{a \in A(s)}{\arg\max} \; C_{d-1}\big(T(s,a)\big)
```

The bot tries every legal move, asks how good the resulting board is with $`d-1`$ own moves still to come, and plays the best one. Ties go to the first direction in the order DOWN, LEFT, RIGHT, UP.

### After a move: averaging over the spawn

```math
C_k(s') =
\begin{cases}
H(s') & k = 0 \\[4pt]
\dfrac{1}{|E(s')|} \displaystyle\sum_{c \in E(s')} \Big[\, 0.9 \, M_k(s' + 2@c) + 0.1 \, M_k(s' + 4@c) \,\Big] & k > 0
\end{cases}
```

$`C_k`$ is the value of a board right after one of my moves, with $`k`$ own moves still to come: if none are left, the heuristic scores the board. Otherwise the new tile can land on any empty cell with equal chance and is a 2 (90%) or a 4 (10%), the game's real spawn odds, so the value is the average over all those outcomes.

After a legal move there is always at least one empty cell (a merge frees a cell, and a slide without a merge needs one), so the average is always defined.

### Then my next move

```math
M_k(s) =
\begin{cases}
\underset{a \in A(s)}{\max} C_{k-1}\big(T(s,a)\big) & A(s) \neq \emptyset \\[4pt]
-10^9 & A(s) = \emptyset
\end{cases}
```

$`M_k`$ is the value of a board after the spawn, when it is my turn: I take the best legal move. If no move is possible the game is over, and that board is worth $`-10^9`$ (`GAME_OVER_VALUE`), far below any real heuristic score.

Because the game-over value enters the average with its probability, the search steers away from moves with a real chance of dying soon. It is a weighted risk, not a hard ban. The code docstring bounds $`|H|`$ at roughly $`6 \times 10^7`$, so $`-10^9`$ is always worse than any real board.

### The heuristic at the leaves

```math
H(s) = 270\,\text{empty}(s) - 47\,\text{mono}(s) - 30\,\text{smooth}(s) + 2000\,\text{corner}(s)
```

$`H`$ is a weighted sum of four terms, and higher is better. All terms use tile exponents $`r`$ (empty is 0, a 2 is 1, a 4 is 2, ..., a 512 is 9), not tile values.

**empty** (weight 270, from nneonneo/2048-ai) is the number of empty cells. Free cells mean room to keep playing.

**mono** (weight 47, power 4, from nneonneo/2048-ai) is a penalty and is subtracted. For each of the 8 lines (4 rows, 4 columns) with exponents $`r_0 \dots r_3`$:

```math
L = \sum_{i=1}^{3} \max(0,\, r_{i-1}^4 - r_i^4)
```

```math
R = \sum_{i=1}^{3} \max(0,\, r_i^4 - r_{i-1}^4)
```

```math
\text{penalty} = \min(L, R)
```

$`L`$ adds up the drops when reading a line left to right and $`R`$ adds up the rises, so a line that only rises or only falls costs nothing. `mono` is the sum over the 8 lines; empty cells count as $`r = 0`$, and the fourth power makes big tiles matter far more than small ones.

**smooth** (weight 30, an untuned starting guess) is a penalty:

```math
\text{smooth}(s) = \sum_{\ell} \; \sum_{(a,b) \in N(\ell)} |r_a - r_b|
```

Here $`\ell`$ runs over the 8 lines and $`N(\ell)`$ is the set of neighbouring tile pairs in that line, with empty cells skipped. It adds up the size gaps between tiles that sit next to each other in a line. Similar tiles next to each other are easy to merge.

**corner** (weight 2000, an untuned starting guess) is 1 if a tile with the largest exponent sits in any of the four corners, otherwise 0.

Scale example (from the formulas, checked against the code's row table). A lone 512 ($`r = 9`$) in an inner cell of a row or column (not at either end), with empty cells on both sides in that line, costs $`9^4 = 6561`$ in that line, which is $`47 \times 6561 = 308{,}367`$ after the weight. The same tile at either end of that line costs 0 in that line, and a tile in a corner is at the end of both its row and its column. For comparison, the whole corner bonus is 2000, and a lone 8 ($`r = 3`$) in an inner cell already costs $`47 \times 81 = 3{,}807`$. This is why monotonicity dominates the heuristic and the corner term is nearly redundant (see the ablation).

### A worked example

The board is `TRAP_GRID` from `tests/test_lookahead_expectimax.py` (rows from top to bottom, 0 is empty):

```
 2  16  32   4
 4   2  16   2
16 256  16   0
 4   8   4   2
```

The legal moves are DOWN, RIGHT and UP. The values below were computed with the project code (they are not stored in `results/`).

**lookahead-1** scores $`H`$ right after each move: DOWN -457,696; RIGHT -430,605; UP -445,891. It picks RIGHT. After RIGHT the third row is `0 16 256 16`, and the board has empty = 1, mono = 9,135, smooth = 51 and corner = 0, so $`H = 270 \cdot 1 - 47 \cdot 9135 - 30 \cdot 51 + 0 = 270 - 429{,}345 - 1{,}530 = -430{,}605`$.

**lookahead-2** looks at the spawn after RIGHT. There is one empty cell (row 3, column 1). A 2 there (p = 0.9) leaves no legal move, so the game is over ($`-10^9`$). A 4 there (p = 0.1) allows a best follow-up with $`H = -426{,}738`$.

```math
C_1 = 0.9 \cdot (-10^9) + 0.1 \cdot (-426{,}738) = -900{,}042{,}673.8
```

Greedy RIGHT looks best right now, but it loses the game on the next spawn 90% of the time. One chance layer is enough to see that.

For UP the board becomes `2 16 32 4 / 4 2 32 4 / 16 256 4 0 / 4 8 0 0` (the merge gain of 36 is not used by the search), with 3 empty cells. The best follow-up $`H`$ per spawn:

| Empty cell | tile 2 (p 0.9) | tile 4 (p 0.1) |
|---|---|---|
| row 3, col 4 | -444,426 | -422,933 |
| row 4, col 3 | -430,138 | -429,373 |
| row 4, col 4 | -430,138 | -429,373 |

```math
C_1 = \frac{1}{3} \sum_{c} \big(0.9\,v_2(c) + 0.1\,v_4(c)\big) = -434{,}133.2
```

Every spawn after UP leaves a playable board, so its value is just a slightly worse heuristic score. The lookahead-2 values are DOWN -450,357.7, RIGHT -900,042,673.8 and UP -434,133.2, so it picks UP. lookahead-3 gives DOWN -379,912.8, RIGHT -900,042,583.4 and UP -372,936.8, so it also picks UP.

### Cost: why the search stops at depth 3

A chance node has $`2|E|`$ children (each empty cell, tile 2 or 4), and a max node has at most 4. Assuming the number of empty cells stays at a constant $`E`$, the number of leaf evaluations without any caching is roughly:

```math
N_{\text{leaves}} \approx 4^d \, (2E)^{d-1}
```

Each of the $`d`$ own moves has up to 4 options and each of the $`d-1`$ spawns has $`2E`$ outcomes, so every extra level multiplies the work by about $`8E`$. This is an approximate estimate under the constant-$`E`$ assumption, not a bound: merges can increase the number of empty cells, while illegal moves and the transposition table reduce the work.

For $`E = 6`$ the estimate gives 192 leaves at $`d = 2`$, 9,216 at $`d = 3`$ and 442,368 at $`d = 4`$, about 48 times more per level (derived).

Measured cost (`results/lookahead_timing.csv`, transposition table on, all boards): mean 0.0170 ms per move at depth 1, 0.5132 ms at depth 2, 9.787 ms at depth 3 and 130.52 ms at depth 4 (32 boards only). Depth 4 is above the 100 ms mean budget, so it is not a registered bot. Depth 3 in real games averages 6.572 ms (`results/phase5_summary.csv`), its slowest move is 61.349 ms, and no move was over 100 ms.

The search is exact by design. nneonneo/2048-ai uses probability pruning and an adaptive depth; this project does not, so that all leaves sit at the same depth for every bot and the depth comparison is clean. A transposition table and a leaf cache (reset every move) only speed the search up: values are bit-identical with and without them (tested).

## Experimental method

**Engine and rules.** The board is a 4x4 grid. A move slides all tiles to one side and merges equal neighbours; each tile merges at most once per move. After a legal move one tile spawns on a uniformly random empty cell (2 with 90%, 4 with 10%). The score is the sum of the values of merged tiles. A move that changes nothing is illegal and is not counted. The game ends when no direction changes the board. The engine stores the board as one 64-bit integer (16 cells of 4 bits, each holding the tile exponent), with lookup tables over all 65,536 rows for left and right moves and a transpose for up and down. Every `Game` has its own `random.Random(seed)`, so a seed fixes a game.

**Correctness tests.**
- The bitboard engine is cross-checked against an independent list-based reference engine on random boards.
- Bots never play an illegal move; the runner records a game exactly as a manual replay does.
- The heuristic's table-based `evaluate` matches a naive grid-based computation on 10,000 random boards.
- The expectimax bot matches an independent slow reference expectimax (`tests/reference_expectimax.py`) on 300 boards at depth 2 and 30 at depth 3. Per-move values agree to relative tolerance 1e-9 and the chosen move is the same.
- The trap board of the worked example is a test: `lookahead-1` chooses RIGHT and `lookahead-2` chooses UP.
- The full suite has 438 passing tests at the time of writing (counted by `pytest`, not from `results/`).

**Games and seeds.** Each bot plays seeds 0-99, with no cap on the number of moves. The random bot's seed equals the game seed. Phase 5 ran as one sequential process on a quiet machine (Python 3.12.7, macOS, 2026-12-11).

**Statistics.**
- Mean score: 95% percentile bootstrap CI with 10,000 resamples (seed 20261211).
- Reach rates: Wilson 95% CI. A game "reached" a tile if its max tile is at least that tile.
- Paired comparisons (ablation): paired bootstrap CI of the score difference, and an exact McNemar test on the games where exactly one of the two bots reached 2048. A Holm correction is applied over the 12 leave-one-out comparisons (4 variants x 3 depths).

**Corner agreement boards.** The 5,000 boards for the move-agreement test (T1) were sampled with `random.Random(6)` from a pool of 47,972 boards taken from the `full` depth-3 games, seeds 0-19.

**Timing rules.** Only the `choose_move` call is timed, not the game step. Benchmarks ran sequentially on a quiet machine. The parallel Phase 6 outcome runs (6 processes) are flagged `timing_comparable = False` and are not used for timing; Phase 6 timing comes from a separate sequential run. A Phase 2 benchmark disturbed by other work was up to 33% slower, so only runs measured back to back are compared. The timing pool is the boards before each move in `lookahead-2` games with seeds 100-109, bucketed by number of empty cells and sampled with `random.Random(12345)`: 50 per bucket for depths 1-3 and the first 8 per bucket for depth 4. Each board is timed once after one warm-up call.

**Consistency checks.** `results/phase5_checks.csv` (53 rows, all passed): seeds 0-9 of all five bots match the 10-game smoke runs of Phase 4 exactly in score, max tile and moves, and a rerun of `lookahead-3` on seeds 0, 1 and 2 is identical. `results/phase6_checks.csv` (325 rows, all passed): all 3,900 expected (bot, seed) pairs are present, the `full` replays equal the Phase 5 rows, and reruns of seeds 0-2 per variant are identical.

**Provenance.** The `git_commit` column in the Phase 5 and Phase 6 CSVs names the last commit before the run (`560f369` and `74e8a5c`). The runner and ablation changes of those phases were not committed yet when the runs were made; the search and heuristic code are the same as in those commits.

## Results

### Score, reach rate and max tile

Mean score with a bootstrap CI:

| Bot | Mean score | 95% bootstrap CI of mean | Median score | Std score |
|---|---|---|---|---|
| `random` | 1,084.72 | 980.28 - 1,195.44 | 1,032 | 545.11 |
| `corner` | 2,590.84 | 2,365.12 - 2,822.84 | 2,610 | 1,178.78 |
| `lookahead-1` | 4,671.40 | 4,324.91 - 5,022.84 | 4,512 | 1,778.77 |
| `lookahead-2` | 25,293.80 | 23,000.43 - 27,685.35 | 25,322 | 12,162.94 |
| `lookahead-3` | 46,674.88 | 42,765.68 - 50,739.31 | 40,322 | 20,301.52 |

*Source: results/phase5_summary.csv.*

Reach rates:

| Bot | Reached 2048 | 2048 rate | Wilson 95% CI | 1024 rate | 4096 rate | Median move to 2048 |
|---|---|---|---|---|---|---|
| `random` | 0 / 100 | 0.00 | 0 - 0.037 | 0.00 | 0.00 | - |
| `corner` | 0 / 100 | 0.00 | 0 - 0.037 | 0.00 | 0.00 | - |
| `lookahead-1` | 0 / 100 | 0.00 | 0 - 0.037 | 0.00 | 0.00 | - |
| `lookahead-2` | 61 / 100 | 0.61 | 0.512 - 0.700 | 0.89 | 0.07 | 1064 |
| `lookahead-3` | 91 / 100 | 0.91 | 0.838 - 0.952 | 0.99 | 0.38 | 1070 |

*Source: results/phase5_summary.csv. The median move counts only games that reached 2048.*

![2048 reach rate per bot with Wilson 95% CI; x labels show mean ms per move](../results/figures/reach_2048.png)

*Source: results/phase5_summary.csv (figure: experiments/make_figures.py).*

Number of games per max tile:

| Bot | 32 | 64 | 128 | 256 | 512 | 1024 | 2048 | 4096 | 8192 |
|---|---|---|---|---|---|---|---|---|---|
| `random` | 8 | 40 | 44 | 8 | 0 | 0 | 0 | 0 | 0 |
| `corner` | 1 | 9 | 34 | 54 | 2 | 0 | 0 | 0 | 0 |
| `lookahead-1` | 0 | 0 | 9 | 54 | 37 | 0 | 0 | 0 | 0 |
| `lookahead-2` | 0 | 0 | 0 | 2 | 9 | 28 | 54 | 7 | 0 |
| `lookahead-3` | 0 | 0 | 0 | 1 | 0 | 8 | 53 | 37 | 1 |

*Source: results/phase5_summary.csv.*

![Games per max tile, by bot](../results/figures/max_tile_distribution.png)

*Source: results/phase5_summary.csv (figure: experiments/make_figures.py).*

Observations:
- Each step up in lookahead helps a lot. The mean score ratios are 1.80 for `lookahead-1` over `corner`, 5.41 for `lookahead-2` over `lookahead-1` and 1.85 for `lookahead-3` over `lookahead-2` (derived).
- The Wilson intervals of `lookahead-2` (0.512-0.700) and `lookahead-3` (0.838-0.952) do not overlap, and neither do the bootstrap CIs of their mean scores. The three bots that do not look past a tile spawn (`random`, `corner` and `lookahead-1`) reach 2048 in none of 100 games, which only bounds their rate below 3.7%.
- Depth 3 pays off after 2048. The median move at which 2048 is first reached is almost the same for both expectimax bots (1064 and 1070, over different sets of games), but 38 of the 100 `lookahead-3` games reach 4096 or more, against 7 for `lookahead-2`. This is also why the `lookahead-3` mean score (46,675) is above its median (40,322).
- `lookahead-2` is less safe: 11 of its games end below 1024, and two (seeds 19 and 36) end at 256 with scores 4,952 and 3,616, in the range of `lookahead-1` (results/phase5_games.csv).
- The 10-game smoke test of Phase 4 gave a higher 2048 rate for `lookahead-2` (6 of 10) than the 100 games (61 of 100). Ten games are too few for rates, which is why the 100-game numbers are used.

### Time per move

Time per move over all moves of the 100 games, in ms:

| Bot | Total moves | Mean | Median | p95 | Max | Moves over 100 ms |
|---|---|---|---|---|---|---|
| `random` | 11,776 | 0.00169 | 0.00167 | 0.00204 | 0.01754 | 0 |
| `corner` | 22,834 | 0.00156 | 0.00154 | 0.00183 | 0.01783 | 0 |
| `lookahead-1` | 35,788 | 0.01641 | 0.01729 | 0.01879 | 0.05554 | 0 |
| `lookahead-2` | 133,481 | 0.3942 | 0.3867 | 0.6788 | 9.966 | 0 |
| `lookahead-3` | 227,923 | 6.572 | 6.059 | 13.939 | 61.349 | 0 |

*Source: results/phase5_summary.csv.*

`lookahead-3` costs 16.7 times the mean time per move of `lookahead-2` (derived). No move of any bot took more than 100 ms in these 500 games.

Timing by depth on a fixed pool of boards (mean ms per `choose_move`, transposition table on, by number of empty cells):

| Depth | 0-3 | 4-7 | 8-11 | 12-15 | All | p95 (all) | Max (all) |
|---|---|---|---|---|---|---|---|
| 1 | 0.0209 | 0.0177 | 0.0157 | 0.0138 | 0.0170 | 0.0243 | 0.0496 |
| 2 | 0.2617 | 0.4551 | 0.6341 | 0.7017 | 0.5132 | 0.7775 | 0.9009 |
| 3 | 3.310 | 8.363 | 13.161 | 14.314 | 9.787 | 16.383 | 18.015 |
| 4 (32 boards) | 45.90 | 132.52 | 200.98 | 142.69 | 130.52 | 224.13 | 257.22 |

*Source: results/lookahead_timing.csv.*

Effect of the transposition table (mean ms with the table off divided by mean ms with it on):

| Depth | Table off, all (ms) | Table on, all (ms) | Speedup, all | 0-3 | 4-7 | 8-11 | 12-15 |
|---|---|---|---|---|---|---|---|
| 2 | 0.8062 | 0.5132 | 1.57x | 1.17x | 1.43x | 1.59x | 1.80x |
| 3 | 54.967 | 9.787 | 5.62x | 2.19x | 3.27x | 5.12x | 8.24x |

*Source: results/lookahead_timing.csv (speedups derived).*

![Mean time per move by depth, log scale, with the 100 ms line](../results/figures/time_per_move_by_depth.png)

*Source: results/lookahead_timing.csv (figure: experiments/make_figures.py).*

Observations:
- The mean cost grows by about 30 times from depth 1 to 2, 19 times from depth 2 to 3 and 13 times from depth 3 to 4 (derived). Depth 4 is above the 100 ms mean budget, and also in three of its four buckets, so it is not registered. Its 0-3 bucket (45.90 ms) is below the budget, but the sample is small (8 boards per bucket).
- The table matters most for open boards: 8.24x at depth 3 with 12-15 empty cells. Without it, depth 3 costs 117.98 ms on average in that bucket (max 155.36 ms) against 14.31 ms with it.
- The in-game `lookahead-3` mean (6.572 ms) is lower than the pool mean (9.787 ms). The pool takes the same number of boards from each empty-cell bucket, so open, expensive boards weigh more than in real games. This follows from how the pool is built; the in-game bucket distribution was not measured. The pool also holds positions from `lookahead-2` games only.
- Rare single-game spikes exist. The `lookahead-2` max of 9.966 ms is in one game (seed 53); every other per-game max is below 1.4 ms (results/phase5_games.csv). The Phase 4 spikes at seeds 0 and 9 (13.992 and 5.255 ms, results/phase4_smoke_games.csv) did not recur when the same games were replayed. The cause was not found.

## Ablation: which part of the heuristic matters?

The ablation switches one heuristic weight to 0 at a time (`no-empty`, `no-mono`, `no-smooth`, `no-corner`), keeps the other weights, and plays seeds 0-99 at depths 1, 2 and 3. At depth 3, the `full` rows for seeds 20-99 are the Phase 5 games.

Mean score and number of games out of 100 that reached 2048:

| Variant | d1 score | d1 reach | d2 score | d2 reach | d3 score | d3 reach |
|---|---|---|---|---|---|---|
| full | 4,671.40 | 0 | 25,293.80 | 61 | 46,674.88 | 91 |
| no-empty | 4,507.32 | 0 | 25,608.76 | 55 | 43,267.24 | 84 |
| no-mono | 4,070.48 | 0 | 13,494.60 | 11 | 20,732.48 | 33 |
| no-smooth | 3,940.08 | 0 | 23,632.52 | 46 | 49,518.56 | 91 |
| no-corner | 4,643.20 | 0 | 26,611.32 | 58 | 52,968.76 | 90 |

*Source: results/phase6_summary.csv.*

The 4096 rate at depth 3 is 0.38 (`full`), 0.38 (`no-empty`), 0.00 (`no-mono`), 0.49 (`no-smooth`) and 0.54 (`no-corner`).

Leave-one-out against `full`, paired. The score difference is `full` minus the variant, with an unadjusted paired bootstrap 95% CI. Reach is `full` / variant. The McNemar p is exact, with the Holm-adjusted p in brackets.

| Depth | Removed | Score diff (CI) | Reach | McNemar p (Holm) |
|---|---|---|---|---|
| 1 | empty | +164.08 (-311.0, 629.0) | 0 / 0 | 1.0 (1.0) |
| 1 | mono | +600.92 (-23.4, 1194.2) | 0 / 0 | 1.0 (1.0) |
| 1 | smooth | +731.32 (254.2, 1215.9) | 0 / 0 | 1.0 (1.0) |
| 1 | corner | +28.20 (-97.2, 160.8) | 0 / 0 | 1.0 (1.0) |
| 2 | empty | -314.96 (-3879.5, 3272.6) | 61 / 55 | 0.488 (1.0) |
| 2 | mono | +11,799.20 (8940.7, 14606.5) | 61 / 11 | 8.14e-13 (8.95e-12) |
| 2 | smooth | +1,661.28 (-1814.1, 5035.5) | 61 / 46 | 0.0357 (0.357) |
| 2 | corner | -1,317.52 (-4515.2, 1887.8) | 61 / 58 | 0.766 (1.0) |
| 3 | empty | +3,407.64 (-1887.2, 8865.8) | 91 / 84 | 0.210 (1.0) |
| 3 | mono | +25,942.40 (21602.4, 30380.9) | 91 / 33 | 2.08e-14 (2.50e-13) |
| 3 | smooth | -2,843.68 (-8365.1, 2673.6) | 91 / 91 | 1.0 (1.0) |
| 3 | corner | -6,293.88 (-12098.9, -574.8) | 91 / 90 | 1.0 (1.0) |

*Source: results/phase6_paired.csv.*

**Monotonicity carries the heuristic.** Removing it cuts 2048 reach from 61 to 11 at depth 2 and from 91 to 33 at depth 3 (Holm p 8.95e-12 and 2.50e-13). It is the only term with a significant 2048 effect after Holm at any depth. At depth 1 no variant reaches 2048, so McNemar has nothing to compare. For score, two unadjusted paired CIs exclude 0: removing smoothness at depth 1 lowers the score (+731.32, CI [254.2, 1215.9]), and removing the corner term at depth 3 raises it (-6,293.88, CI [-12098.9, -574.8]). These score CIs are not corrected for multiple comparisons (Holm is applied only to the McNemar p-values), so they are suggestive, not conclusive. Effects on the 4096 rate were not tested. Removing smoothness at depth 2 has raw McNemar p = 0.0357, which does not survive Holm (0.357). Every variant gains from depth 3: the reach gain from depth 2 to depth 3 is +30 for `full`, +29 for `no-empty`, +22 for `no-mono`, +45 for `no-smooth` and +32 for `no-corner`, and `no-mono` has the smallest score gain (+7,237.88) (derived).

### The corner term

The Phase 3 suspicion was that the corner term is redundant, because monotonicity already pushes big tiles to the ends of lines, and so into corners (see the scale example in the math section). This was pre-registered in `PLAN.md` as the primary test, with this decision rule: "ineffective" if move agreement is at least 99% at every depth AND McNemar p >= 0.05 AND the paired score CI contains 0; "useful" if `full` is significantly better; "harmful" if `no-corner` is significantly better.

| Criterion | Result |
|---|---|
| Move agreement >= 99% (5,000 boards) | depth 1: 1.0000 (0 differ); depth 2: 0.9994 (3); depth 3: 0.9982 (9). Met. |
| McNemar p >= 0.05 | depth 1 p = 1; depth 2 p = 0.766 (61 vs 58); depth 3 p = 1 (91 vs 90); depth 2 on 500 seeds p = 1 (293 vs 294). Met. |
| Paired score CI contains 0 | depth 1 [-97.2, 160.8] yes; depth 2 [-4515.2, 1887.8] yes; depth 2 on 500 seeds [-2129.8, 586.9] yes; depth 3 [-12098.9, -574.8] no. |
| Verdict | "harmful: no-corner significantly better in at least one test, full in none" |

*Source: results/phase6_corner_verdict.csv.*

The verdict "harmful" comes from one criterion only: at depth 3 (seeds 0-99), `no-corner` is better by 6,293.9 points and the paired CI lies entirely below 0. All other criteria held. It should not be read as stronger than the data:
- The CI is unadjusted and one of many comparisons.
- The larger depth-2 test on 500 seeds shows no difference (-746.4, CI [-2129.8, 586.9], reach 293 vs 294).
- 2048 reach at depth 3 is 91 vs 90. The difference lies in score and in the 4096 rate (0.38 against 0.54), which was not tested.
- Depth 3 ran on 100 seeds only.

Supporting tests:
- **T1, move agreement** (results/phase6_corner_agreement.csv). `full` and `no-corner` choose the same move on 100% of 5,000 boards at depth 1, 99.94% at depth 2 and 99.82% at depth 3. Disagreements occur only on boards with 6 or more empty cells (depth 2: 3 of 905 such boards; depth 3: 9 of 905). The corner term differs between root children on 48.8% of boards (2,442 of 5,000), but the child chosen by `full` already has the largest tile in a corner on 99.6% (4,980 of 5,000). So monotonicity already puts the largest tile in a corner.
- **T3, overlap with monotonicity** (results/phase6_paired.csv, A minus B, seeds 0-99):

| Comparison | Depth | Score diff (CI) | Reach A / B | McNemar p |
|---|---|---|---|---|
| only-mono-corner vs only-mono | 1 | -16.00 (-108.0, 77.4) | 0 / 0 | 1.0 |
| only-mono-corner vs only-mono | 2 | -951.96 (-3251.4, 1265.6) | 35 / 34 | 1.0 |
| no-mono vs no-mono-corner | 1 | +1,253.36 (794.1, 1734.9) | 0 / 0 | 1.0 |
| no-mono vs no-mono-corner | 2 | +2,182.16 (453.0, 4016.4) | 11 / 2 | 0.0225 |

  With monotonicity on, adding the corner term changes nothing detectable. With monotonicity off, `no-mono` (which keeps the corner term) scores higher than `no-mono-corner` (which drops it), so the corner term is not useless in itself, only redundant given monotonicity.
- **T4, corner weight sweep** (results/phase6_corner_sweep.csv, depth 2, seeds 0-499, reach out of 500). Corner weight 0: mean score 27,189.92 and reach 294. Weight 2000: 26,443.54 and 293. Weight 20,000: 26,266.54 and 279. Weight 200,000: 26,042.83 and 286. `full` (2000) against 20,000: +177.0 (CI -1308.1, 1623.3), McNemar p 0.324; against 200,000: +400.7 (CI -1331.8, 2089.7), p 0.688.

### Time in the ablation

Time per move at depth 3, sequential timing run, seeds 0-9:

| Variant | Total moves | Mean ms | Median | p95 | Max | Moves > 100 ms |
|---|---|---|---|---|---|---|
| full | 23,546 | 6.276 | 5.810 | 13.071 | 61.852 | 0 |
| no-empty | 21,592 | 5.416 | 4.769 | 12.349 | 19.512 | 0 |
| no-mono | 10,059 | 7.936 | 7.922 | 14.171 | 56.319 | 0 |
| no-smooth | 25,625 | 4.985 | 4.416 | 11.208 | 44.440 | 0 |
| no-corner | 33,422 | 5.381 | 4.811 | 11.784 | 45.409 | 0 |

*Source: results/phase6_timing.csv.*

These means are not a clean per-term cost, because they also depend on game length and board openness (`no-mono` games are short). The parallel outcome runs recorded a few depth-3 moves over 100 ms in results/phase6_summary.csv, but those runs shared the machine and their timing is not comparable. The `full` mean here (6.276 ms, seeds 0-9) is consistent with the Phase 5 pooled mean (6.572 ms, seeds 0-99), though the seed sets differ.

## Limitations

- **Untuned weights.** Only the empty (270) and monotonicity (47, power 4) weights come from a source (nneonneo/2048-ai). Smoothness (30) and corner (2000) are untuned guesses, and the heuristic scale interacts with the game-over value. The numbers say how well lookahead does with this particular heuristic, not how well it could do with a tuned one. The empty and monotonicity weights were tuned by nneonneo/2048-ai for a different, deeper search with more terms, so they may not be optimal for this four-term heuristic.
- **Game-over value not studied.** A tiny non-zero chance of dying, multiplied by the game-over value of $`-10^9`$, can swamp small heuristic differences. If every move loses, the choice among them is arbitrary. Neither effect was studied.
- **Wide intervals.** The Wilson interval for `lookahead-2` is about 0.19 wide (derived), so differences of a few percent between variants cannot be resolved with 100 games.
- **One machine.** All timings come from one machine (macOS, Python 3.12.7), so the time budget statement holds for this machine.
- **Unexplained time spikes.** A few moves in single games are much slower than the p95 (for example 9.966 ms against a p95 of 0.6788 ms for `lookahead-2`, and 61.349 ms against 13.939 ms for `lookahead-3`). These two were not re-timed in a comparable run. The `lookahead-2` spikes of the Phase 4 smoke test (seeds 0 and 9) did not recur when the same games were replayed in Phase 5. The depth-3 maxima of Phase 5 (61.349 ms, seed 16) and of the Phase 6 timing run (61.852 ms, seed 2) are close but come from different seeds; seed 2 is the same game in both runs (same score and moves), yet its Phase 5 max is 20.810 ms (results/phase5_games.csv, results/phase6_timing_games.csv). So at least the seed 2 spike is not tied to a position. The cause was not investigated.
- **Small depth-4 sample.** `lookahead-4` was timed on 32 boards only, and the timing pool is drawn only from `lookahead-2` games. In-game bucket distributions were not measured.
- **Exact search only.** There is no pruning or adaptive depth, so deeper search is expensive, and these results say nothing about how a pruned depth-4 bot would play.
- **The corner verdict rests on one unadjusted CI** (depth 3, 100 seeds), and the 4096 rate difference behind it was not tested.

## Future work

- **The improvement loop (Phase 8 in `PLAN.md`).** Tune the weights (smoothness, corner, and check empty and monotonicity again when those change) against the previous best bot on the same seeds. Use paired seeds and more games, and include the 4096 rate as an outcome.
- **Afford depth 4.** Adaptive depth or a faster implementation might bring depth 4 under 100 ms. Only the 0-3 empty-cell bucket (45.90 ms) is below the budget now, and none of this has been built.
- **Understand the failures.** Which games fail to reach 2048 (39 for `lookahead-2`, 9 for `lookahead-3`), and is it the weights, the game-over value scale or the depth?
- **Investigate the time spikes** using the per-move times in results/phase5_move_times.csv.gz, which has the move index but was not examined.

## Appendix

### Engine and evaluation benchmarks

Phase 1: bitboard against the list reference (median microseconds per call, run `phase1-baseline`; speedup is list divided by bitboard).

| Operation | Bitboard (us/call) | List reference (us/call) | Speedup |
|---|---|---|---|
| move | 1.16 | 4.81 | 4.13x |
| legal_moves | 5.34 | 19.53 | 3.66x |
| is_game_over | 5.33 | 19.68 | 3.69x |

*Source: results/engine_benchmark.csv.*

Phase 2: faster legality checks. Before and after were measured back to back on a quiet machine (runs `phase2-before-rerun-quiet` and `phase2-after-legal-moves-speedup`). Two per-row "move changes this row" tables replace four full moves.

| Operation | Bitboard before (us) | Bitboard after (us) | Speedup | List reference, before run (us) | List reference, after run (us) |
|---|---|---|---|---|---|
| move | 1.064 | 1.073 | 0.99x | 4.634 | 4.634 |
| legal_moves | 4.815 | 1.109 | 4.34x | 18.720 | 18.992 |
| is_game_over | 4.826 | 0.224 | 21.59x | 18.866 | 19.017 |

*Source: results/engine_benchmark.csv.*

`move` was not changed, so its 0.99x is noise. `is_game_over` gains most because it stops at the first legal move; the benchmark boards come from random play, so that figure is optimistic for near-terminal boards. An earlier "before" run was disturbed by other work and is not used (it stays in the CSV under its own label).

Phase 3: heuristic evaluation speed (median microseconds per call).

| Function | us per call | Calls per second |
|---|---|---|
| `empty_term` | 0.192 | 5,202,684 |
| `monotonicity_term` | 0.812 | 1,231,116 |
| `smoothness_term` | 0.794 | 1,258,918 |
| `corner_term` | 0.464 | 2,152,950 |
| `evaluate` (all four terms) | 2.558 | 390,930 |
| `LookaheadBot(1).choose_move` | 15.159 | 65,967 |

*Source: results/eval_benchmark.csv.*

### Smoke tests

The 10-game smoke runs of Phases 3 and 4 (seeds 0-9) are in results/phase3_smoke_summary.csv and results/phase4_smoke_summary.csv. They are not used for any claim; the Phase 5 numbers replace them. They also serve as a consistency check for Phase 5 (seeds 0-9 match exactly).

### Replay and live viewer

`python -m src.viz.replay` records full games to JSON (schema version 1: per move the board before the move, direction, tile movements, spawn, score gain and the think time), and `viewer/replay.html` plays them back in a browser, also side by side for two bots. `python -m src.viz.live` serves the same page with a live mode (one or two bots on the same seed) and a human mode with an advisor bot's hints. Two example replays (`lookahead-2` against `lookahead-3`, seeds 1 and 36) are in results/replays/. All 4 recorded games match results/phase5_games.csv in score, moves and max tile (results/replays/checks.csv). The `ms` values in replays and live games are not benchmark data. The HTML page was checked by hand only.
