# 2048 Bot Report

## Introduction

This project builds bots that play 2048 and compares them on a fixed set of measures. In order of priority, these are the rate of reaching the 2048 tile, the average score, the maximum tile, and the time per move, which must stay under 100 ms. Every random choice is seedable, and experiments use fixed, recorded seeds.

So far five phases are finished.
- Phase 1 is a fast 2048 game engine in pure Python.
- Phase 2 is two baseline bots (a random player and a corner-keeping player), a runner that plays full games and records results, and a faster legality check in the engine.
- Phase 3 is a heuristic board evaluation with four terms and the first search bot, `lookahead-1`, which looks one own move ahead.
- Phase 4 is exact expectimax search. It adds `lookahead-2` and `lookahead-3`, which look two and three own moves ahead and average over the random tile spawn.
- Phase 5 is the 100-game comparison of all five bots (seeds 0-99), with confidence intervals.

In the 100-game comparison, `lookahead-3` reaches 2048 in 91 of 100 games and `lookahead-2` in 61 of 100, whereas `random`, `corner` and `lookahead-1` reach it in none (`results/phase5_summary.csv`). All bots stay under the 100 ms budget on mean time per move; the slowest, `lookahead-3`, averages 6.572 ms. The 10-game smoke tests of Phases 3 and 4 are kept for reference, but the Phase 5 numbers are the ones to use.

## Methods

### Game rules

The game is a 4x4 board on which a move slides all tiles toward the chosen side and merges equal neighbours.
- Each tile merges at most once per move. Merging starts from the side moved toward, so the row `[2,2,2,0]` moved left gives `[4,2,0,0]`.
- After a legal move, one tile spawns on a uniformly random empty cell: a 2 with probability 90% and a 4 with probability 10%.
- The score is the sum of the values of the tiles created by merges.
- A move that changes nothing is illegal. It spawns no tile and is not counted as a move.
- The game is over when no direction changes the board.
- Every `Game` owns its own `random.Random(seed)`, so a seed fully determines a game.
- The largest tile is 32768, and two 32768 tiles do not merge. This is a design limit, documented and tested.

### Bitboard engine

The engine is in `src/game/board.py` (stateless board functions) and `src/game/game.py` (stateful `Game`).
- The board is one 64-bit integer: 16 cells of 4 bits each, each holding the tile exponent (0 is empty, 1 is a 2, 2 is a 4, and so on).
- Left and right moves use lookup tables (result row and score gain) precomputed over all 65,536 possible 16-bit rows.
- Up and down moves transpose the board, apply the row tables, and transpose back.
- The reason is the later expectimax bot, which must generate moves very fast in pure Python to fit the 100 ms budget. Integer boards are also hashable, which suits a transposition table.

A separate list-based engine (`tests/reference_board.py`) is the correctness oracle and the speed baseline (the "list reference").

### Faster legality checks (Phase 2)

In Phase 1, `legal_moves` and `is_game_over` tried all four directions with a full move each. The Phase 4 expectimax bot will call these checks at a very large number of nodes, so they should cost about as much as one move, not four. The new version works as follows.
- Two more tables are built at import over all 65,536 rows: "does a left move change this row" and "does a right move change this row".
- A direction is legal if any of the four rows is flagged. The row check stops at the first flagged row.
- Vertical directions use one transpose of the board, then the same row tables.
- `is_game_over` checks the horizontal directions first, which need no transpose, and returns as soon as one is legal. It transposes only if no horizontal move exists.

### Bots and runner (Phase 2)

- **Bot protocol** (`src/bots/base.py`). A bot has a `name` and `choose_move(board: int) -> Direction`. It is only called on boards that are not game over, must return a legal move, and takes any randomness from its own seeded `random.Random`.
- **RandomBot(seed)**. It picks uniformly among the legal moves. It is the floor that any real strategy must beat.
- **CornerBot**. It is deterministic and returns the first legal move in the order DOWN > LEFT > RIGHT > UP, which tends to keep the large tiles in the bottom-left corner. This is a simple, well-known human strategy. It raises an error on a game-over board.
- **Runner** (`play_game(bot, seed, max_moves=None)`). It plays one game on `Game(seed)` and returns a frozen `GameRecord` with the bot name, seed, score, max tile, number of moves, total time, mean time per move (ms) and max time per move (ms). Only the `choose_move` call is timed, not the game step. If a bot returns an illegal move, the runner raises `RuntimeError`.
- **Runner extension (Phase 5).** `play_game(bot, seed, max_moves=None, record_times=False)`. With `record_times=True`, `GameRecord.move_times_ms` holds the time of every `choose_move` call in ms (otherwise `None`). `GameRecord.first_move_to_tile` is a tuple of `(tile, move)` pairs for 512, 1024 and 2048: the move number at which the tile was first reached, or `None`. A tuple of pairs is used instead of a dict so that the frozen `GameRecord` stays hashable. Default behaviour is unchanged, and search and heuristic code were not touched.

### Heuristic evaluation (Phase 3)

`evaluate(board, weights)` in `src/bots/heuristics.py` is a weighted sum of four terms. All terms work on tile exponents r (0 is empty, 1 is a 2, 2 is a 4, and so on), not on tile values.

`evaluate = empty * empty_cells - monotonicity * mono - smoothness * smooth + corner * corner`

- **Empty:** the number of empty cells.
- **Monotonicity:** for each row and column, `left` is the sum over the three neighbour pairs of max(0, r[i-1]^4 - r[i]^4), and `right` is the same with the sign swapped. The penalty is min(left, right), so a row that is monotone in either direction costs 0. Empty cells count as rank 0.
- **Smoothness:** the sum of |r_a - r_b| over neighbouring non-empty cells, skipping empty cells in between.
- **Corner:** 1 if a tile with the maximum exponent sits in any of the four corners, otherwise 0.

Monotonicity and smoothness are penalties and are subtracted. A weight of 0 switches its term off completely, which the Phase 6 ablation will use.

For speed, the empty count, monotonicity, smoothness and the row maximum are precomputed once at import over all 65,536 rows, like the move tables. A board evaluation sums the row lookups, and the column terms use the same tables on the transposed board. The corner term takes the maximum of the four row maxima and checks the four corner cells.

Starting weights (`DEFAULT_WEIGHTS`):

| Term | Weight | Provenance |
|---|---|---|
| empty | 270 | nneonneo/2048-ai |
| monotonicity | 47 (power 4) | nneonneo/2048-ai |
| smoothness | 30 | unsourced starting guess, not tuned |
| corner | 2000 | unsourced starting guess, not tuned |

nneonneo's code has no smoothness or corner term, so those two weights are guesses to be tuned later.

### Lookahead bots (Phases 3 and 4)

`LookaheadBot(depth, weights, use_tt=True)` in `src/bots/lookahead_bot.py` is named `lookahead-{depth}`. A depth-d bot looks at d of its own moves. Between two own moves it averages over the tile spawn. After its last own move it evaluates the board with the heuristic, without a further spawn. `lookahead-1` is therefore greedy (Phase 3, behaviour unchanged), and `lookahead-2` and deeper are expectimax (Phase 4).

- **Root.** Every legal move is applied, and its value is the value of the moved board with `depth - 1` own moves left. Ties go to the first direction in DOWN, LEFT, RIGHT, UP.
- **Chance node** (after an own move, if moves are left). Every empty cell is equally likely and gets a 2 (p = 0.9) or a 4 (p = 0.1). The value is the average over cells.
- **Max node** (after a spawn). The best value over the moves that change the board. A board with no such move is game over and gets `GAME_OVER_VALUE = -1e9`. This value is finite, far below any `evaluate` result, and makes the search minimise the chance of dying first.
- **Exact search.** There is no probability pruning and no score gain is added. nneonneo/2048-ai prunes with a probability threshold and a dynamic depth limit. That would make the search approximate and put leaves at different depths, which would blur the depth comparison.
- **Speedups that do not change results.** A transposition table (one dict per remaining depth, keyed by the board after an own move, storing the chance-node value), a leaf-evaluation cache, and bit operations to find empty cells. The table and cache are created fresh for every move. `use_tt=False` switches them off for testing.
- **Registry.** `src/bots/registry.py` provides `make_bot(name, seed)` for `random`, `corner`, `lookahead-1`, `lookahead-2` and `lookahead-3`. `lookahead-4` exists as `LookaheadBot(4)` but is not registered. It is only timed in this phase.
- **Time budget.** The mean time per move must stay below 100 ms. p95 and max are only reported.

## Experimental Setup

### Correctness tests

- Engine tests (Phase 1): merge cases in all four directions, a cross-check of the bitboard engine against the list reference on random boards, spawn ratio and spawn position, seed determinism, illegal moves, game-over detection, and grid round-trips.
- Bot and runner tests (Phase 2):
  - Bots never play an illegal move over 20 games.
  - RandomBot is reproducible per seed and differs across seeds. It is roughly uniform on a fixed board and handles a board with a single legal move.
  - CornerBot follows its priority order in each case and raises an error on a game-over board.
  - `GameRecord` matches a manual replay of the game.
  - `max_moves` stops a game early.
  - The timing fields are consistent.
  - An illegal move raises an error.
- Heuristic and lookahead tests (Phase 3), 74 new tests (193 in total, all passing):
  - Each heuristic term on hand-built boards.
  - The table-based `evaluate` against a naive grid-based computation on 10,000 random boards.
  - A weight of 0 removes its term exactly.
  - `lookahead-1` plays only legal moves, picks the best-evaluated move, is deterministic and follows the tie-break order.
  - The registry names map to the right bots.
- Expectimax tests (Phase 4), 226 tests in total, all passing (about 16 s including 3 slow tests; counts from `pytest`, not from `results/`):
  - The bot matches an independent slow reference expectimax (`tests/reference_expectimax.py`) on 300 boards at depth 2 and 30 at depth 3. Per-move values agree to relative tolerance 1e-9 and the chosen move is the same.
  - Hand-built boards: a single empty cell gives exactly the 0.9 / 0.1 average, and a game-over node gets `GAME_OVER_VALUE`.
  - A trap board where `lookahead-1` picks RIGHT, after which a spawn can end the game, and `lookahead-2` picks UP, which is safe.
  - Transposition table on and off give bit-identical values (500 boards at depth 2, 12 at depth 3).
  - Legal moves only over full `lookahead-2` games and a capped `lookahead-3` game, plus determinism, no state between calls, and registry names.
- Runner extension tests (Phase 5), 238 tests in total, all passing (about 17 s including slow tests; counts from `pytest`, not from `results/`):
  - `move_times_ms` has one entry per move and agrees with the total, mean and max time fields; it is `None` when `record_times=False`, and the game result is the same either way.
  - `first_move_to_tile` matches an independent step-by-step replay (games that reach 512 and games that do not), has exactly the milestone tiles in order, is monotone, and is `None` exactly when the tile was not reached.
  - `GameRecord` stays hashable, and `max_moves` truncation works with `record_times`.

### Engine benchmark

All engine numbers come from `results/engine_benchmark.csv`.
- Seed 20240601, Python 3.12.7, platform `macOS-10.16-x86_64-i386-64bit`.
- The benchmark boards come from random play.
- Each operation is run for 5 repeats per engine, and the median of the repeats is reported (the `microseconds_per_call` column).
- A `move` call is one direction on one board (8,000 calls per repeat). `legal_moves` and `is_game_over` are one call per board (2,000 calls per repeat).
- Rows are grouped by `run_label` and `engine`:
  - `phase1-baseline`: the Phase 1 engine (engine_version `afd5ded`).
  - `phase2-before-rerun-quiet`: the Phase 2 "before" run, which is the Phase 1 engine measured again on a quiet machine.
  - `phase2-after-legal-moves-speedup`: the Phase 2 "after" run. Its bitboard rows carry engine_version `afd5ded-dirty` because the change was not committed yet.
  - `phase2-before-legal-moves-speedup`: an earlier "before" run that was disturbed by other work (see Discussion). It is not used in the tables.

### Evaluation benchmark and smoke games (Phase 3)

- `results/eval_benchmark.csv`: median of 5 repeats, 2,000 boards per repeat taken from a pool of 3,329 boards (positions before each move in 10 `lookahead-1` games), seed 20240601, Python 3.12.7.
- `results/phase3_smoke_games.csv` and `results/phase3_smoke_summary.csv`: 10 games each for `random`, `corner` and `lookahead-1`, seeds 0 to 9. This is a smoke test, not the Phase 5 experiment, and 10 games are too few for reach rates or reliable comparisons.

### Timing benchmark and smoke games (Phase 4)

- `results/lookahead_timing.csv`: a pool of boards taken before each move in `lookahead-2` games (seeds 100-109), bucketed by number of empty cells and sampled with seed 12345. Depths 1-3 use 50 boards per bucket (200 in total). Depth 4 uses 8 per bucket (32 in total). Each board is timed once after a warm-up call. TT on and off are timed back to back for depths 2 and 3. The 12-15 bucket has only 81 candidate boards (value from the experiment script output, not stored in the CSV). Python 3.12.7, 2026-12-11, run on top of commit f144502 before the Phase 4 commit.
- `results/phase4_smoke_games.csv` and `results/phase4_smoke_summary.csv`: 10 games each for the five registered bots, seeds 0-9, with the full max-tile histogram and ms/move mean, p95 and max. This is a smoke test, not the Phase 5 experiment.

### Bot experiments (Phase 5)

`experiments/phase5_compare.py` plays seeds 0-99 for `random`, `corner`, `lookahead-1`, `lookahead-2` and `lookahead-3` (the `random` bot seed equals the game seed), with no `max_moves` cap. It ran as one sequential process on a quiet machine under `caffeinate -i` (Python 3.12.7, `macOS-10.16-x86_64-i386-64bit`, 2026-12-11). It is resumable: one row is appended per finished game.
- Score: mean, median, sample standard deviation, and a 95% percentile bootstrap CI of the mean (10,000 resamples, seed 20261211).
- Reach rates: the 2048 rate with a Wilson 95% CI, and the 1024 and 4096 rates without CI. A game counts as reached when its max tile is at least the tile.
- Time: ms per move over all moves of a bot pooled (mean, median, p95, max), and the number of moves over 100 ms.
- Files: `results/phase5_games.csv` (one row per game), `results/phase5_move_times.csv.gz` (raw per-move times, no header), `results/phase5_summary.csv`, `results/phase5_checks.csv`.
- Provenance: the `git_commit` column says `560f369`, but the runner change was not yet committed when the run was made. The code that produced the results is the one in the Phase 5 commit. The search and heuristic code are the same as in `560f369`.
- Consistency checks (`results/phase5_checks.csv`, 53 rows, all passed): seeds 0-9 of all five bots match `results/phase4_smoke_games.csv` exactly in score, max tile and moves (50 rows), and a rerun of `lookahead-3` on seeds 0, 1 and 2 is identical (3 rows).

## Results

### Phase 1: bitboard against the list reference

Source: `results/engine_benchmark.csv`, run_label `phase1-baseline`, median microseconds per call. Speedup is the list reference median divided by the bitboard median.

| Operation | Bitboard (us/call) | List reference (us/call) | Speedup |
|---|---|---|---|
| move | 1.16 | 4.81 | 4.13x |
| legal_moves | 5.34 | 19.53 | 3.66x |
| is_game_over | 5.33 | 19.68 | 3.69x |

`legal_moves` and `is_game_over` each cost about 4.6 `move` calls (5.34 us against 1.16 us), because they try all four directions.

### Phase 2: faster legality checks

Source: `results/engine_benchmark.csv`, run_labels `phase2-before-rerun-quiet` (before) and `phase2-after-legal-moves-speedup` (after), median microseconds per call. The speedup column is bitboard before divided by bitboard after.

| Operation | Bitboard before (us) | Bitboard after (us) | Speedup | List reference, before run (us) | List reference, after run (us) |
|---|---|---|---|---|---|
| move | 1.064 | 1.073 | 0.99x | 4.634 | 4.634 |
| legal_moves | 4.815 | 1.109 | 4.34x | 18.720 | 18.992 |
| is_game_over | 4.826 | 0.224 | 21.59x | 18.866 | 19.017 |

`move` was not changed, so its 0.99x is measurement noise. In the after run, bitboard `legal_moves` is 17.1x and `is_game_over` is 85.1x faster than the list reference (18.992 / 1.109 and 19.017 / 0.224, same CSV). A `legal_moves` call now costs about 1.03x a `move` call (1.109 us against 1.073 us).

### Phase 3: evaluation speed

Source: `results/eval_benchmark.csv`, median microseconds per call.

| Function | us per call | Calls per second |
|---|---|---|
| `empty_term` | 0.192 | 5,202,684 |
| `monotonicity_term` | 0.812 | 1,231,116 |
| `smoothness_term` | 0.794 | 1,258,918 |
| `corner_term` | 0.464 | 2,152,950 |
| `evaluate` (all four terms) | 2.558 | 390,930 |
| `LookaheadBot(1).choose_move` | 15.159 | 65,967 |

One `lookahead-1` move costs about 15 us, far below the 100 ms budget. The four terms called separately sum to 2.262 us, close to the 2.558 us of one `evaluate` call.

### Phase 3: bot performance (10-game smoke test, seeds 0 to 9, not the Phase 5 experiment)

Source: `results/phase3_smoke_summary.csv`.

| Bot | Mean score | Median score | Std score | Max score | Mean ms/move | Max ms/move | Max tile 256 / 512 / 1024+ (games) | Reached 2048 |
|---|---|---|---|---|---|---|---|---|
| random | 919.6 | 868.0 | 319.4 | 1500 | 0.00158 | 0.00596 | 0 / 0 / 0 | 0 |
| corner | 2638.8 | 2772.0 | 1512.4 | 6036 | 0.00156 | 0.00513 | 5 / 1 / 0 | 0 |
| lookahead-1 | 4678.0 | 4872.0 | 1846.7 | 7708 | 0.01601 | 0.05458 | 3 / 5 / 0 | 0 |

Games ending below 256 (source: `results/phase3_smoke_games.csv`, because the summary has no such columns):
- random: 5 games at 128 and 5 at 64.
- corner: 3 games at 128 and 1 at 64.
- lookahead-1: 2 games at 128.

The `lookahead-1` mean score is 5.09x random and 1.77x corner (ratios of the summary values). Its games last from 167 to 542 moves (`moves` column of the games CSV).

### Phase 4: lookahead timing

Source: `results/lookahead_timing.csv`, mean ms per `choose_move`, TT on, by number of empty cells.

| Depth | 0-3 | 4-7 | 8-11 | 12-15 | All | p95 (all) | Max (all) |
|---|---|---|---|---|---|---|---|
| 1 | 0.0209 | 0.0177 | 0.0157 | 0.0138 | 0.0170 | 0.0243 | 0.0496 |
| 2 | 0.2617 | 0.4551 | 0.6341 | 0.7017 | 0.5132 | 0.7775 | 0.9009 |
| 3 | 3.310 | 8.363 | 13.161 | 14.314 | 9.787 | 16.383 | 18.015 |
| 4 (32 boards) | 45.90 | 132.52 | 200.98 | 142.69 | 130.52 | 224.13 | 257.22 |

Effect of the transposition table (mean ms with TT off divided by mean ms with TT on, ratios of CSV values):

| Depth | TT off, all (ms) | TT on, all (ms) | Speedup, all | 0-3 | 4-7 | 8-11 | 12-15 |
|---|---|---|---|---|---|---|---|
| 2 | 0.8062 | 0.5132 | 1.57x | 1.17x | 1.43x | 1.59x | 1.80x |
| 3 | 54.967 | 9.787 | 5.62x | 2.19x | 3.27x | 5.12x | 8.24x |

`lookahead-2` and `lookahead-3` stay far under the 100 ms budget. Without the TT, `lookahead-3` costs 117.98 ms on average in the 12-15 bucket (max 155.36 ms), against 14.31 ms with it. `lookahead-4` has a mean of 130.52 ms over 32 boards, above the budget. This is a small sample (8 boards per bucket). Its 0-3 bucket mean is 45.90 ms.

### Phase 4: bot performance (10-game smoke test, seeds 0 to 9, not the Phase 5 experiment)

Source: `results/phase4_smoke_summary.csv`.

| Bot | Mean score | Median score | Std score | Max score | Mean ms/move | p95 ms/move | Max ms/move |
|---|---|---|---|---|---|---|---|
| random | 919.6 | 868.0 | 319.4 | 1500 | 0.0016 | 0.0020 | 0.0182 |
| corner | 2638.8 | 2772.0 | 1512.4 | 6036 | 0.0015 | 0.0018 | 0.0379 |
| lookahead-1 | 4678.0 | 4872.0 | 1846.7 | 7708 | 0.0159 | 0.0214 | 0.0962 |
| lookahead-2 | 24456.8 | 24300.0 | 9868.4 | 38444 | 0.4127 | 0.6987 | 13.9920 |
| lookahead-3 | 47886.4 | 42296.0 | 18779.4 | 80232 | 6.2029 | 12.9368 | 29.9575 |

Number of games per max tile (same file):

| Bot | 64 | 128 | 256 | 512 | 1024 | 2048 | 4096 | Reached 2048 |
|---|---|---|---|---|---|---|---|---|
| random | 5 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| corner | 1 | 3 | 5 | 1 | 0 | 0 | 0 | 0 |
| lookahead-1 | 0 | 2 | 3 | 5 | 0 | 0 | 0 | 0 |
| lookahead-2 | 0 | 0 | 0 | 0 | 4 | 6 | 0 | 6 |
| lookahead-3 | 0 | 0 | 0 | 0 | 0 | 7 | 3 | 10 |

The `lookahead-2` mean score is 5.23x `lookahead-1`, and `lookahead-3` is 1.96x `lookahead-2` (ratios of the summary values). The `random`, `corner` and `lookahead-1` rows match the Phase 3 smoke test.

### Phase 5: 100-game comparison (seeds 0-99)

Source for all tables: `results/phase5_summary.csv`.

| Bot | Mean score | 95% bootstrap CI of mean | Median score | Std score |
|---|---|---|---|---|
| random | 1084.72 | 980.28 - 1195.44 | 1032.0 | 545.11 |
| corner | 2590.84 | 2365.12 - 2822.84 | 2610.0 | 1178.78 |
| lookahead-1 | 4671.40 | 4324.91 - 5022.84 | 4512.0 | 1778.77 |
| lookahead-2 | 25293.80 | 23000.43 - 27685.35 | 25322.0 | 12162.94 |
| lookahead-3 | 46674.88 | 42765.68 - 50739.31 | 40322.0 | 20301.52 |

Ratios of the means (my division): `lookahead-1` / `corner` 1.80, `lookahead-2` / `lookahead-1` 5.41, `lookahead-3` / `lookahead-2` 1.85.

| Bot | Reached 2048 | 2048 rate | Wilson 95% CI | 1024 rate | 4096 rate | Median move to 2048 |
|---|---|---|---|---|---|---|
| random | 0 / 100 | 0.00 | 0 - 0.0370 | 0.00 | 0.00 | - |
| corner | 0 / 100 | 0.00 | 0 - 0.0370 | 0.00 | 0.00 | - |
| lookahead-1 | 0 / 100 | 0.00 | 0 - 0.0370 | 0.00 | 0.00 | - |
| lookahead-2 | 61 / 100 | 0.61 | 0.512 - 0.700 | 0.89 | 0.07 | 1064.0 |
| lookahead-3 | 91 / 100 | 0.91 | 0.838 - 0.952 | 0.99 | 0.38 | 1070.0 |

The Wilson lower bound for 0 of 100 is stored in the CSV as 3.47e-18, which is floating-point noise; it is 0. The median move to 2048 counts only games that reached 2048.

Number of games per max tile (same file):

| Bot | 32 | 64 | 128 | 256 | 512 | 1024 | 2048 | 4096 | 8192 |
|---|---|---|---|---|---|---|---|---|---|
| random | 8 | 40 | 44 | 8 | 0 | 0 | 0 | 0 | 0 |
| corner | 1 | 9 | 34 | 54 | 2 | 0 | 0 | 0 | 0 |
| lookahead-1 | 0 | 0 | 9 | 54 | 37 | 0 | 0 | 0 | 0 |
| lookahead-2 | 0 | 0 | 0 | 2 | 9 | 28 | 54 | 7 | 0 |
| lookahead-3 | 0 | 0 | 0 | 1 | 0 | 8 | 53 | 37 | 1 |

Time per move, all moves of the 100 games pooled (ms):

| Bot | Total moves | Mean | Median | p95 | Max | Moves over 100 ms |
|---|---|---|---|---|---|---|
| random | 11776 | 0.00169 | 0.00167 | 0.00204 | 0.01754 | 0 |
| corner | 22834 | 0.00156 | 0.00154 | 0.00183 | 0.01783 | 0 |
| lookahead-1 | 35788 | 0.01641 | 0.01729 | 0.01879 | 0.05554 | 0 |
| lookahead-2 | 133481 | 0.3942 | 0.3867 | 0.6788 | 9.966 | 0 |
| lookahead-3 | 227923 | 6.572 | 6.059 | 13.939 | 61.349 | 0 |

`lookahead-3` costs 16.7x the mean time per move of `lookahead-2` (my division).

## Discussion

**Engine speed in Phase 1.** The bitboard engine is about 4x faster than the list reference on `move` (4.13x) and about 3.7x on the other two operations (`results/engine_benchmark.csv`, `phase1-baseline`). This is well below the planning estimate, so whether it is enough for depth-3 expectimax under 100 ms per move has to be measured in Phase 4.

**Why the legality check gets much faster.** The change removes the cost of four full moves. `is_game_over` gains much more (21.59x) than `legal_moves` (4.34x) because it exits on the first legal move. `legal_moves` must find all legal directions, so it always transposes and checks all four. The benchmark boards come from random play, where most positions have a horizontal move, so the `is_game_over` figure is optimistic for near-terminal boards, where it would have to check all four directions.

**Noise in the first "before" run.** The first "before" run (`phase2-before-legal-moves-speedup`) was slow for unchanged code, because other agents were running at the same time. Its bitboard medians were 1.411 us for `move`, 6.189 us for `legal_moves` and 6.226 us for `is_game_over`, against 1.164, 5.335 and 5.333 us in `phase1-baseline` (+21%, +16%, +17%). Against the quiet rerun (1.064, 4.815, 4.826 us) the differences are +33%, +29% and +29%. The list reference in that run was only about 6% slower (4.903 against 4.634 us for `move`), so the disturbance was not uniform. The "before" was therefore measured again, back to back with the "after" run, on a quiet machine, using a worktree of the Phase 1 commit. The noisy rows stay in the CSV under their own label. The lesson is that benchmarks should be run in isolation. The quiet rerun is also a little faster than `phase1-baseline` (for example 1.064 against 1.164 us for `move`), so only runs from the same session should be compared.

**Greedy lookahead helps, but its variance is high.** In the smoke test `lookahead-1` scores 4678.0 on average, against 2638.8 for `corner` and 919.6 for `random` (`results/phase3_smoke_summary.csv`). Its standard deviation is 1846.7. Seeds 2 and 3 end at 128 (scores 1872 and 1660, `results/phase3_smoke_games.csv`), while five games end at 512. No bot reached 1024 or 2048 in 10 games, so the 2048 reach rate (goal 1) is 0 of 10 for all three. Ten games cannot rank the bots reliably.

**The corner weight is small next to monotonicity.** The monotonicity penalty is 47 times r^4 differences. A single tile strictly inside a line (not at either end) with empty cells around it costs 47*r^4 in that line: 3,807 for an 8, 12,032 for a 16, 308,367 for a 512. The corner bonus is a flat 2000, so from an 8 upward one misplaced tile costs more than the whole bonus. A large tile on an edge but not in a corner is still penalised along that edge, and only in a corner is it at the end of both its row and its column. So monotonicity may already push big tiles into corners, and the corner term may be nearly redundant. This is an inference from the formulas. No ablation has been run yet.

**Weights are untuned.** Only the empty (270) and monotonicity (47, power 4) weights come from a source (nneonneo/2048-ai). Smoothness (30) and corner (2000) are guesses.

**Expectimax is a large step.** In 10 games `lookahead-2` reaches 2048 in 6 and 1024 in the other 4, and `lookahead-3` reaches 2048 in all 10 (3 of them reach 4096). `lookahead-1` never passed 512. Ten games are too few to estimate reach rates, so Phase 5 has to confirm this with 100 games.

**Costs are below the plan's estimates.** The plan estimated about 1-2 ms for `lookahead-2` and about 10-50 ms for `lookahead-3`. The measured pool means are 0.5132 ms and 9.787 ms (`results/lookahead_timing.csv`), and the in-game means are 0.4127 ms and 6.2029 ms (`results/phase4_smoke_summary.csv`). The transposition table matters more than expected: 1.57x at depth 2 and 5.62x at depth 3, and most for open boards (8.24x for 12-15 empty cells at depth 3). Cost per move rises with the number of empty cells, because there are more chance branches.

**Pool mean against in-game mean.** The in-game mean for `lookahead-3` (6.2029 ms) is lower than the pool mean (9.787 ms). The pool takes the same number of boards from each empty-cell bucket, so open, expensive boards weigh more than they do in real games. This explanation follows from how the pool is built; the in-game bucket distribution was not measured. The pool also holds positions from `lookahead-2` games only, so it is a proxy for the other bots.

**Unexplained spikes.** The `lookahead-2` max time per move is 13.992 ms (seed 0), about 20x its p95 of 0.6987 ms, and seed 9 has 5.255 ms (`results/phase4_smoke_games.csv`). The cause was not investigated. Under the approved rule (mean below 100 ms) these do not affect the budget, but they are not explained.

**`lookahead-4`.** Its mean over 32 boards is 130.52 ms, above the budget, so it is not registered. It is cheaper than the plan's estimate (0.5-2 s), and its 0-3 bucket mean is 45.90 ms. An adaptive depth or a faster implementation might bring it under the budget. This is not shown: the sample is small (8 boards per bucket), the other buckets are above 130 ms, and no such scheme was built.

**Reach rates over 100 games (Phase 5).** `lookahead-3` reaches 2048 in 91 of 100 games (Wilson 95% CI 0.838-0.952) and `lookahead-2` in 61 of 100 (0.512-0.700). The two intervals do not overlap, and the bootstrap CIs of their mean scores (42765.68-50739.31 and 23000.43-27685.35) do not overlap either. The three bots without search reach 2048 in none of 100 games, which only bounds their rate at 3.7% from above. The 10-game smoke results (6 of 10 and 10 of 10) were higher than the 100-game rates. `lookahead-2` is less safe than it looked: 11 of its games end below 1024, and two (seeds 19 and 36) end at 256 with scores 4952 and 3616, in the range of `lookahead-1` (`results/phase5_games.csv`).

**Depth 3 helps after 2048.** The median move at which 2048 is first reached is almost the same for both expectimax bots (1064.0 and 1070.0, over different subsets of games). The difference is what happens next: 38 of the 100 `lookahead-3` games reach 4096 or more, against 7 for `lookahead-2`. The `lookahead-3` mean score (46674.88) is above its median (40322.0) because of these long games.

**Time budget in 100 games.** All five bots stay under 100 ms: no move of any bot in 500 games took more than 100 ms, and `lookahead-3` has a mean of 6.572 ms, p95 of 13.939 ms and max of 61.349 ms. The in-game `lookahead-3` mean is again below the Phase 4 pool mean (9.787 ms), as the Phase 4 explanation expected; the in-game bucket distribution is still not measured.

**The `lookahead-2` max-time spike (Phase 4 question).** Seeds 0 and 9 replay the same games in Phase 5 (same score, max tile and moves), and their per-game max times are now 0.888 and 0.849 ms, so the Phase 4 spikes (13.992 and 5.2547 ms) did not recur. Over 100 games the overall max is 9.966 ms, in one game (seed 53); all other per-game maxima in `results/phase5_games.csv` are below 1.4 ms. That max is 14.7x the pooled p95 of 0.6788 ms (my division). The spike is rare, not tied to a position (the same game played again was fast), and its size varies. The data does not show its cause, and it was not investigated further. `lookahead-3` shows the same single-game pattern (max 61.349 ms against p95 13.939 ms).

**Open questions.**
- Which games fail to reach 2048 (39 for `lookahead-2`, 9 for `lookahead-3`), and is it the heuristic weights, the `GAME_OVER_VALUE` scale or the search depth? (Phases 6 and 7.)
- What causes the rare single-game time spikes? The raw per-move file `results/phase5_move_times.csv.gz` has the move index but it was not examined.
- Could `lookahead-4` lift the reach rate and be made affordable, for example with adaptive depth or a faster implementation?
- The Wilson interval of `lookahead-2` is about 0.19 wide (my subtraction), so comparing tuned variants that differ by a few percent will need more games or paired seeds.
- Is the timing pool large enough? The 12-15 bucket has only 81 candidate boards, and the pool comes only from `lookahead-2` games.
- Smoothness (30) and corner (2000) are still untuned guesses, and the heuristic scale interacts with `GAME_OVER_VALUE` (Phase 6 ablation and Phase 7 tuning). Do smoothness and corner help at all? (From Phase 3.)
- Should the engine benchmark include near-terminal boards, so that the `is_game_over` number is not optimistic? (From Phase 2.)
- Should benchmark runs be isolated from other work by default? (From Phase 2.)
- The one-time cost of building the row tables at import was not saved to `results/`, so it is not quantified. (From Phase 2.)

## Conclusion

The project has a bitboard 2048 engine about 4x faster than a list-based reference, a Bot protocol, two baseline bots, a four-term heuristic with per-row lookup tables, the greedy `lookahead-1` and the exact expectimax bots `lookahead-2` and `lookahead-3`. In a 100-game comparison (seeds 0-99, `results/phase5_summary.csv`), `lookahead-3` reaches 2048 in 91 games (Wilson 95% CI 0.838-0.952) with a mean score of 46674.88, and `lookahead-2` in 61 games (0.512-0.700) with 25293.80. `random`, `corner` and `lookahead-1` reach 2048 in none (mean scores 1084.72, 2590.84 and 4671.40). All bots stay under the 100 ms budget: `lookahead-3` averages 6.572 ms per move (p95 13.939, max 61.349), and no move in 500 games took more than 100 ms. `lookahead-4` averaged 130.52 ms over 32 boards in Phase 4 and is not registered. The consistency checks passed (seeds 0-9 match the Phase 4 smoke games, and a `lookahead-3` rerun is identical). Two of the four heuristic weights are untuned guesses, and the 9 `lookahead-3` and 39 `lookahead-2` games that missed 2048 are not yet explained. Phases 6 and 7 (ablation and tuning) address this.
