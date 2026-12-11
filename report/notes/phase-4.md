# Phase 4 Lab Note: Expectimax `lookahead-2` and `lookahead-3`

## What we built

- `src/bots/lookahead_bot.py`: `LookaheadBot(depth, weights=DEFAULT_WEIGHTS, use_tt=True)` now works for any depth >= 1. The `NotImplementedError` of Phase 3 is gone. Depth < 1 still raises `ValueError`. New public pieces: `root_values(board)` (search value of every legal root move, in tie-break order) and the constant `GAME_OVER_VALUE = -1e9`.
- `src/bots/registry.py`: `BOT_NAMES` is now `random`, `corner`, `lookahead-1`, `lookahead-2`, `lookahead-3`. `lookahead-4` is deliberately NOT registered (see decisions).
- `experiments/lookahead_timing.py` -> `results/lookahead_timing.csv`, and `experiments/smoke_lookahead.py` -> `results/phase4_smoke_games.csv` and `results/phase4_smoke_summary.csv`.
- `tests/test_lookahead_expectimax.py`, `tests/reference_expectimax.py` (independent slow reference) and `tests/conftest.py`.

Decisions approved by the user (PLAN.md, 2026-12-11):
- The time budget is a mean time per move below 100 ms. p95 and max are only reported.
- `GAME_OVER_VALUE = -1e9`.
- `lookahead-2` and `lookahead-3` use exact search, with no probability pruning.
- `lookahead-4` is measured in the timing benchmark only.

## Algorithm and why

**Definition.** A depth-d bot looks at d of its own moves. Between two own moves it averages over the tile spawn. After its last own move it evaluates the board with the Phase 3 heuristic, with no further spawn. So `lookahead-1` is the greedy bot from Phase 3 and `lookahead-2` and deeper are expectimax.

**Nodes** (from `lookahead_bot.py`):
- Root: every legal move is applied. Its value is the value of the moved board with `depth - 1` own moves left. Ties go to the first direction in DOWN, LEFT, RIGHT, UP (strict comparison), as in Phase 3.
- Leaf: after an own move with 0 moves left, `evaluate(board, weights)`.
- Chance node (after an own move with moves left): every empty cell is equally likely, and gets a 2 with p = 0.9 or a 4 with p = 0.1. The value is the average over cells. Empty cells are visited in ascending index order, so the summation order is fixed.
- Max node (after a spawn): the best value over the moves that change the board. A board with no such move gets `GAME_OVER_VALUE`. Inner nodes use `move` plus `new != board` instead of `legal_moves`.
- No score gain is added. The search is exact: no probability pruning.

**Why exact, no pruning.** nneonneo/2048-ai cuts branches with `CPROB_THRESH_BASE = 0.0001` and a dynamic depth limit (`research/notes.md`, from `2048.cpp`). That makes the search approximate and the leaves sit at different depths, which would blur the depth comparison. The research note says the exact bots must not use it, so it is recorded for Phase 7 only.

**Why -1e9.** Per `research/notes.md`: it is finite (no inf or nan in averages), far below any `evaluate` value, and with probability weighting it makes the search minimise the chance of dying first, which matches goal 1 (reach rate). The module docstring gives a rough bound of about 6e7 on the largest penalty, so a real board is always worth more than a dead one (rough bound by the coder, and a test checks 300 random boards). The research note lists risks that were not studied here: a tiny non-zero death probability times 1e9 can swamp small heuristic differences, and if every move loses, the choice is arbitrary.

**Speedups that do not change results** (`use_tt=True`, the default; `use_tt=False` for testing):
- A transposition table with one dict per `depth_left`, keyed by the board after an own move, storing the chance-node value. It is created fresh in every `root_values` call, so no state is kept between moves. Per `research/notes.md` this is where move orders merge.
- A leaf cache for `evaluate` within one move.
- Empty cells are found with bit operations on the board integer (`board | board >> 1`, `| >> 2`, masked with `0x1111...`).

## Tests

226 tests pass (`python -m pytest -q tests/`, about 16 s including 3 slow tests). The count and time come from the command, not from a file in `results/`; 226 - 193 = 33 new tests since Phase 3 (my subtraction). The new tests are in `tests/test_lookahead_expectimax.py`:

- Reference match: the bot is compared with an independent slow expectimax (`tests/reference_expectimax.py`, built on the list-based `reference_board.py`) on 300 boards at depth 2 and 30 boards at depth 3 (the depth-3 test builds a list of at least 28 boards and is marked slow). Per-root-move values agree to relative tolerance 1e-9 and the chosen move is the same. The depth-2 sample is required to contain at least 30 crowded boards (3 or fewer empty cells), so game-over nodes occur inside the search.
- Hand-built boards: a single empty cell gives exactly the weighted 0.9 / 0.1 average; a game-over node gets `GAME_OVER_VALUE`; `GAME_OVER_VALUE` is below `evaluate` on 300 random boards.
- Trap board: `TRAP_GRID` is a position where `lookahead-1` picks RIGHT, after which a spawn can end the game, and `lookahead-2` picks UP, after which no spawn can end it. The test checks both claims by enumerating the spawns.
- TT on/off is bit-identical (exact equality, no tolerance) on 500 boards at depth 2 and 12 boards at depth 3.
- Legal moves over full `lookahead-2` games (seeds 0-2) and a capped `lookahead-3` game, determinism, no state between calls, registry names, and `lookahead-4` not registered.

## Results

Sources: `results/lookahead_timing.csv`, `results/phase4_smoke_summary.csv`, `results/phase4_smoke_games.csv`. All runs: 2026-12-11, Python 3.12.7, `macOS-10.16-x86_64-i386-64bit`, git commit `f144502` (the working tree was not yet committed).

### Timing (`results/lookahead_timing.csv`)

Method (from `experiments/lookahead_timing.py` and the CSV columns): the pool is the set of boards before each move in `lookahead-2` games with seeds 100-109. Boards are bucketed by the number of empty cells and sampled with `random.Random(12345)`: 50 boards per bucket for depths 1-3 (200 in total), and the first 8 per bucket for depth 4 (32 in total). Each board is timed once after one warm-up call. TT on and TT off are timed back to back for depths 2 and 3. The pool sizes are printed by the script but not stored in the CSV. The 12-15 bucket has only 81 candidate boards (value reported by the experiment-runner from the script output; it cannot be checked in `results/`), which are few for 50 samples, so that bucket is built from a small part of 10 games.

Mean ms per `choose_move` (TT on) by number of empty cells:

| Depth | 0-3 | 4-7 | 8-11 | 12-15 | All | p95 (all) | Max (all) |
|---|---|---|---|---|---|---|---|
| 1 | 0.0209 | 0.0177 | 0.0157 | 0.0138 | 0.0170 | 0.0243 | 0.0496 |
| 2 | 0.2617 | 0.4551 | 0.6341 | 0.7017 | 0.5132 | 0.7775 | 0.9009 |
| 3 | 3.310 | 8.363 | 13.161 | 14.314 | 9.787 | 16.383 | 18.015 |
| 4 (8 boards per bucket, 32 in all) | 45.90 | 132.52 | 200.98 | 142.69 | 130.52 | 224.13 | 257.22 |

TT speedup (mean ms with TT off divided by mean ms with TT on, my division of CSV values):

| Depth | TT off, all (ms) | TT on, all (ms) | Speedup, all | 0-3 | 4-7 | 8-11 | 12-15 |
|---|---|---|---|---|---|---|---|
| 2 | 0.8062 | 0.5132 | 1.57x | 1.17x | 1.43x | 1.59x | 1.80x |
| 3 | 54.967 | 9.787 | 5.62x | 2.19x | 3.27x | 5.12x | 8.24x |

Without TT, `lookahead-3` has mean 54.97 ms overall, and 117.98 ms in the 12-15 bucket (max 155.36 ms). With TT the same bucket costs 14.31 ms. So the TT is what keeps depth 3 far under the budget on open boards.

`lookahead-4` (TT on): mean 130.52 ms over 32 boards, above the 100 ms budget. Its 0-3 bucket mean is 45.90 ms (p95 77.44, max 84.54), its other three buckets are 132.52, 200.98 and 142.69 ms. With 8 boards per bucket these are small samples, not reliable estimates.

### Smoke games (`results/phase4_smoke_summary.csv`, `results/phase4_smoke_games.csv`)

10 games per bot, seeds 0-9. This is NOT the Phase 5 experiment. Ten games are too few for reliable reach rates; Phase 5 runs 100 per bot. The `random`, `corner` and `lookahead-1` rows were re-run in the same file and agree with the Phase 3 smoke numbers for the scores.

| Bot | Mean score | Median score | Std score | Max score | Total moves | Mean ms/move | p95 ms/move | Max ms/move |
|---|---|---|---|---|---|---|---|---|
| random | 919.6 | 868.0 | 319.4 | 1500 | 1056 | 0.0016 | 0.0020 | 0.0182 |
| corner | 2638.8 | 2772.0 | 1512.4 | 6036 | 2241 | 0.0015 | 0.0018 | 0.0379 |
| lookahead-1 | 4678.0 | 4872.0 | 1846.7 | 7708 | 3545 | 0.0159 | 0.0214 | 0.0962 |
| lookahead-2 | 24456.8 | 24300.0 | 9868.4 | 38444 | 13125 | 0.4127 | 0.6987 | 13.9920 |
| lookahead-3 | 47886.4 | 42296.0 | 18779.4 | 80232 | 23546 | 6.2029 | 12.9368 | 29.9575 |

Max-tile histogram (games, from the `n_max_tile_*` columns):

| Bot | 64 | 128 | 256 | 512 | 1024 | 2048 | 4096 | Reached 2048 |
|---|---|---|---|---|---|---|---|---|
| random | 5 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| corner | 1 | 3 | 5 | 1 | 0 | 0 | 0 | 0 |
| lookahead-1 | 0 | 2 | 3 | 5 | 0 | 0 | 0 | 0 |
| lookahead-2 | 0 | 0 | 0 | 0 | 4 | 6 | 0 | 6 |
| lookahead-3 | 0 | 0 | 0 | 0 | 0 | 7 | 3 | 10 |

`n_reached_2048` counts a game as reached when its max tile is 2048 or higher, so for `lookahead-3` it is 7 + 3 = 10 (consistent with the histogram).

Ratios (my division): `lookahead-2` mean score is 5.23x `lookahead-1` (24456.8 / 4678.0); `lookahead-3` is 1.96x `lookahead-2` (47886.4 / 24456.8). `lookahead-3` mean ms/move is 15.0x that of `lookahead-2` (6.2029 / 0.4127). Game lengths: `lookahead-2` from 560 to 2051 moves, `lookahead-3` from 1417 to 3736 (min and max of the `moves` column).

## Surprises

- Expectimax is a big step, not a small one. In 10 games `lookahead-2` has 6 games at 2048 and 4 at 1024, whereas `lookahead-1` never got past 512. `lookahead-3` reached 2048 in all 10 games, and 3 of them reached 4096. Ten games are still too few for reach rates (6/10 and 10/10 have wide uncertainty), but the gap to goal 1 looks large.
- Costs are far below the plan's estimates (PLAN.md: `lookahead-2` about 1-2 ms, `lookahead-3` about 10-50 ms mean, `lookahead-4` about 0.5-2 s). Measured: `lookahead-2` 0.4127 ms in games and 0.5132 ms in the pool, `lookahead-3` 6.2029 ms in games and 9.787 ms in the pool, `lookahead-4` 130.52 ms in the pool. The TT matters more than the research note expected. It said "modest win at depth 2-3" (marked UNSOURCED); it is 1.57x at depth 2 and 5.62x at depth 3 here.
- The cost per move rises with empty cells, not with crowding: for depth 3 it is 3.310 ms with 0-3 empty cells and 14.314 ms with 12-15 (more chance branches).
- `lookahead-2` max ms/move is 13.992 in seed 0, far above its p95 of 0.6987 (about 20x, my division) and above the pool max of 0.9009. Seed 9 also has a high max (5.2547). The cause was not investigated. A one-off disturbance on the machine, garbage collection or something in the search are all possible; nothing here tells which.
- In-game mean ms/move for `lookahead-3` (6.2029) is lower than the pool mean (9.787). The pool takes 50 boards per empty-cell bucket, so the open, expensive boards (12-15 empty) carry the same weight as the crowded ones, while real games spend most moves on crowded boards. So the pool mean is a conservative figure, not a per-game figure. This is my explanation from how the pool is built; I did not measure the in-game bucket distribution.
- The pool comes from `lookahead-2` games, so it holds the positions `lookahead-2` reaches. `lookahead-3` and `lookahead-4` play differently and reach other positions. The timing is therefore a proxy for their real games.

## Open questions

- `lookahead-4` mean (130.52 ms over 32 boards) is above the budget, but it is cheaper than the plan's estimate, and its 0-3 bucket mean (45.90 ms) is under 100 ms. An adaptive depth (deeper when few cells are empty) or a faster implementation might bring it under the budget. This is not shown here: the sample is small (8 per bucket), the 4-7 and 8-11 buckets are above 130 ms, and no adaptive scheme was built or measured. It would also be a different bot from a fixed-depth `lookahead-4`.
- What causes the `lookahead-2` max spike of 13.992 ms (seed 0) and 5.255 ms (seed 9)? Phase 5 logs p95 and max for 100 games and can show if it recurs.
- How many of the 100 Phase 5 games reach 2048 for `lookahead-2` and `lookahead-3`? 6/10 and 10/10 are only smoke numbers.
- The pool is built from `lookahead-2` games and its 12-15 bucket has only 81 candidate boards. A larger pool, or one from each bot's own games, would make the timing sturdier.
- The weights are still untuned guesses for smoothness (30) and corner (2000), and the heuristic scale interacts with `GAME_OVER_VALUE` (research note risks (a)-(c)). Phase 6 ablation and Phase 7 tuning address this.
- Game length: the longest smoke game is 3736 moves (`lookahead-3`, seed 3). Phase 5 should decide whether to use the runner's optional `max_moves` cap, since deeper bots play much longer games.
