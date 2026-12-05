# 2048 Bot Report

## Introduction

This project builds bots that play 2048 and compares them on a fixed set of measures. In order of priority, these are the rate of reaching the 2048 tile, the average score, the maximum tile, and the time per move, which must stay under 100 ms. Every random choice is seedable, and experiments use fixed, recorded seeds.

So far three phases are finished.
- Phase 1 is a fast 2048 game engine in pure Python.
- Phase 2 is two baseline bots (a random player and a corner-keeping player), a runner that plays full games and records results, and a faster legality check in the engine.
- Phase 3 is a heuristic board evaluation with four terms and the first search bot, `lookahead-1`, which looks one own move ahead.

The baselines and `lookahead-1` give the later expectimax bots (`lookahead-2`, `lookahead-3`, and deeper if they stay under 100 ms per move) something concrete to beat. The only bot results so far come from a 10-game smoke test (see Results). The full experiments with 100 games per bot come in Phase 5.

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

### The `lookahead-1` bot (Phase 3)

`LookaheadBot(depth, weights)` in `src/bots/lookahead_bot.py` is named `lookahead-{depth}`. Only depth 1 is implemented now. For each legal move it evaluates the board after the move, without simulating a tile spawn, and picks the best value. Illegal moves are never evaluated. Ties are broken deterministically in the order DOWN, LEFT, RIGHT, UP. Depth 2 and deeper (expectimax with chance nodes) come in Phase 4. `src/bots/registry.py` provides `make_bot(name, seed)` for `random`, `corner` and `lookahead-1`.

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

### Bot experiments

Apart from the 10-game smoke test above, bot results come from the full experiments in Phase 5, with 100 games per bot.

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

### Bot performance (10-game smoke test, seeds 0 to 9, not the Phase 5 experiment)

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

## Discussion

**Engine speed in Phase 1.** The bitboard engine is about 4x faster than the list reference on `move` (4.13x) and about 3.7x on the other two operations (`results/engine_benchmark.csv`, `phase1-baseline`). This is well below the planning estimate, so whether it is enough for depth-3 expectimax under 100 ms per move has to be measured in Phase 4.

**Why the legality check gets much faster.** The change removes the cost of four full moves. `is_game_over` gains much more (21.59x) than `legal_moves` (4.34x) because it exits on the first legal move. `legal_moves` must find all legal directions, so it always transposes and checks all four. The benchmark boards come from random play, where most positions have a horizontal move, so the `is_game_over` figure is optimistic for near-terminal boards, where it would have to check all four directions.

**Noise in the first "before" run.** The first "before" run (`phase2-before-legal-moves-speedup`) was slow for unchanged code, because other agents were running at the same time. Its bitboard medians were 1.411 us for `move`, 6.189 us for `legal_moves` and 6.226 us for `is_game_over`, against 1.164, 5.335 and 5.333 us in `phase1-baseline` (+21%, +16%, +17%). Against the quiet rerun (1.064, 4.815, 4.826 us) the differences are +33%, +29% and +29%. The list reference in that run was only about 6% slower (4.903 against 4.634 us for `move`), so the disturbance was not uniform. The "before" was therefore measured again, back to back with the "after" run, on a quiet machine, using a worktree of the Phase 1 commit. The noisy rows stay in the CSV under their own label. The lesson is that benchmarks should be run in isolation. The quiet rerun is also a little faster than `phase1-baseline` (for example 1.064 against 1.164 us for `move`), so only runs from the same session should be compared.

**Greedy lookahead helps, but its variance is high.** In the smoke test `lookahead-1` scores 4678.0 on average, against 2638.8 for `corner` and 919.6 for `random` (`results/phase3_smoke_summary.csv`). Its standard deviation is 1846.7. Seeds 2 and 3 end at 128 (scores 1872 and 1660, `results/phase3_smoke_games.csv`), while five games end at 512. No bot reached 1024 or 2048 in 10 games, so the 2048 reach rate (goal 1) is 0 of 10 for all three. Ten games cannot rank the bots reliably.

**The corner weight is small next to monotonicity.** The monotonicity penalty is 47 times r^4 differences. A single tile strictly inside a line (not at either end) with empty cells around it costs 47*r^4 in that line: 3,807 for an 8, 12,032 for a 16, 308,367 for a 512. The corner bonus is a flat 2000, so from an 8 upward one misplaced tile costs more than the whole bonus. A large tile on an edge but not in a corner is still penalised along that edge, and only in a corner is it at the end of both its row and its column. So monotonicity may already push big tiles into corners, and the corner term may be nearly redundant. This is an inference from the formulas. No ablation has been run yet.

**Weights are untuned.** Only the empty (270) and monotonicity (47, power 4) weights come from a source (nneonneo/2048-ai). Smoothness (30) and corner (2000) are guesses.

**Open questions.**
- Do smoothness and corner help at all, and how should the weights be tuned? The Phase 6 ablation and tuning address this.
- How much will expectimax add in Phase 4 over `lookahead-1`, especially for the 2048 reach rate?
- Is a depth of 3 or more affordable? A `lookahead-1` move costs about 15 us, and deeper search multiplies the node count, so this must be measured in Phase 4.
- The smoke summary CSV has max-tile counts only from 256 up. The Phase 5 summary should carry a full max-tile histogram.
- Should the engine benchmark include near-terminal boards, so that the `is_game_over` number is not optimistic? (From Phase 2.)
- Should benchmark runs be isolated from other work by default? (From Phase 2.)
- The one-time cost of building the row tables at import was not saved to `results/`, so it is not quantified. (From Phase 2.)

## Conclusion

The project now has a bitboard 2048 engine that is about 4x faster than a list-based reference, with legality checks that cost about as much as one move (Phase 2). It also has a Bot protocol, two baseline bots (RandomBot and CornerBot), a runner, and a four-term heuristic evaluation with per-row lookup tables. The first search bot, `lookahead-1`, picks the move whose resulting board has the best heuristic value, at about 15 us per move. In a 10-game smoke test it averaged 4678.0 points, against 2638.8 for the corner bot and 919.6 for the random bot. It is also the most variable, with games ending at 128 and at 512, and no bot reached 1024 or 2048. These numbers come from only 10 games per bot, and two of the four weights are untuned guesses. Phase 4 adds the expectimax bots `lookahead-2` and `lookahead-3`, and the 100-game experiments in Phase 5 will measure the 2048 reach rate properly.
