# 2048 Bot Report

## Introduction

This project builds bots that play 2048 and compares them on a fixed set of measures. In order of priority, these are the rate of reaching the 2048 tile, the average score, the maximum tile, and the time per move, which must stay under 100 ms. Every random choice is seedable, and experiments use fixed, recorded seeds.

So far two phases are finished.
- Phase 1 is a fast 2048 game engine in pure Python.
- Phase 2 is two baseline bots (a random player and a corner-keeping player), a runner that plays full games and records results, and a faster legality check in the engine.

The baselines give the later bots (heuristic search and expectimax) something concrete to beat. Results for the bots themselves are not available yet. They come with the full experiments in Phase 5.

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

### Bot experiments

Bot results are not part of this version of the report. Score, max tile, 2048 reach rate and time per move for RandomBot and CornerBot come from the full experiments in Phase 5, with 100 games per bot.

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

### Bot performance

`results/` contains no bot results yet. They come in Phase 5.

## Discussion

**Engine speed in Phase 1.** The bitboard engine is about 4x faster than the list reference on `move` (4.13x) and about 3.7x on the other two operations (`results/engine_benchmark.csv`, `phase1-baseline`). This is well below the planning estimate, so whether it is enough for depth-3 expectimax under 100 ms per move has to be measured in Phase 4.

**Why the legality check gets much faster.** The change removes the cost of four full moves. `is_game_over` gains much more (21.59x) than `legal_moves` (4.34x) because it exits on the first legal move. `legal_moves` must find all legal directions, so it always transposes and checks all four. The benchmark boards come from random play, where most positions have a horizontal move, so the `is_game_over` figure is optimistic for near-terminal boards, where it would have to check all four directions.

**Noise in the first "before" run.** The first "before" run (`phase2-before-legal-moves-speedup`) was slow for unchanged code, because other agents were running at the same time. Its bitboard medians were 1.411 us for `move`, 6.189 us for `legal_moves` and 6.226 us for `is_game_over`, against 1.164, 5.335 and 5.333 us in `phase1-baseline` (+21%, +16%, +17%). Against the quiet rerun (1.064, 4.815, 4.826 us) the differences are +33%, +29% and +29%. The list reference in that run was only about 6% slower (4.903 against 4.634 us for `move`), so the disturbance was not uniform. The "before" was therefore measured again, back to back with the "after" run, on a quiet machine, using a worktree of the Phase 1 commit. The noisy rows stay in the CSV under their own label. The lesson is that benchmarks should be run in isolation. The quiet rerun is also a little faster than `phase1-baseline` (for example 1.064 against 1.164 us for `move`), so only runs from the same session should be compared.

**Open questions.**
- Is `legal_moves` now cheap enough relative to `move` for expectimax? This is measured in Phase 4 against the 100 ms budget.
- Should the benchmark include near-terminal boards, so that the `is_game_over` number is not optimistic?
- Should benchmark runs be isolated from other work by default?
- The one-time cost of building the row tables at import was not saved to `results/`, so it is not quantified.

## Conclusion

The project now has a bitboard 2048 engine that is about 4x faster than a list-based reference. It also has a Bot protocol, two baseline bots (RandomBot and CornerBot), and a runner that records score, max tile, moves and per-move time. A Phase 2 change to the engine made `legal_moves` 4.3x and `is_game_over` 21.6x faster, so a legality check now costs about as much as one move. The `is_game_over` figure is measured on boards from random play and is optimistic for near-terminal boards. How well the baselines play is not yet measured. This comes with the 100-game experiments in Phase 5, followed by the heuristic and expectimax bots.
