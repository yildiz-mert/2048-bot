# Phase 2 Lab Note: Baseline Bots and Faster Legality Checks

## What we built

Bots in `src/bots/` and a faster `legal_moves` / `is_game_over` in `src/game/board.py`.

- `base.py`: the `Bot` protocol. A bot has a `name` and `choose_move(board: int) -> Direction`. It is only called on boards that are not game over, must return a legal move, and takes any randomness from its own seeded `random.Random`.
- `random_bot.py`: `RandomBot(seed)` picks uniformly among `legal_moves(board)` with its own `random.Random(seed)`.
- `corner_bot.py`: `CornerBot` is deterministic. It returns the first legal move in the order DOWN > LEFT > RIGHT > UP (the `CORNER_PRIORITY` tuple), which tends to keep the large tiles in the bottom-left corner. It raises `ValueError` on a game-over board.
- `runner.py`: `play_game(bot, seed, max_moves=None) -> GameRecord`. It plays one game on `Game(seed)`. The frozen `GameRecord` holds `bot_name`, `seed`, `score`, `max_tile`, `moves`, `total_time_s`, `mean_move_time_ms` and `max_move_time_ms`. Only the `bot.choose_move` call is timed (`time.perf_counter`); the game step is not. If a bot returns an illegal move, `play_game` raises `RuntimeError`.
- Engine speedup: `legal_moves` and `is_game_over` no longer try four full moves (see below).

Verification (`tests/test_bots.py`, `tests/test_runner.py`): bots never play an illegal move over 20 games; RandomBot is reproducible per seed and differs across seeds; RandomBot is roughly uniform on a fixed board and handles a single legal move; CornerBot priority in each case and the error on a game-over board; the bot protocol attributes and names; `GameRecord` matches a manual replay, `max_moves` stops early, the timing fields, and the illegal-move error.

## Algorithm and why

Why these two bots: RandomBot is the floor, any real strategy must beat it. CornerBot is a simple, well-known human strategy (keep the big tile in one corner, avoid moving up). Together they give the later bots (heuristic, expectimax) something concrete to beat.

Why the speedup: the Phase 4 expectimax bot will call the legality check at a very large number of nodes, so it should cost about as much as one `move`, not four.
- Two more tables are built at import over all 65,536 rows: "does a left move change this row" and "does a right move change this row".
- A direction is legal if any of the four rows is flagged. The row check uses `or`, so it stops at the first flagged row.
- Vertical moves need one transpose of the board, then the same row tables.
- `is_game_over` checks the horizontal directions first (no transpose) and returns as soon as one is legal; it transposes only if no horizontal move exists.

## Results

Source: `results/engine_benchmark.csv`. Medians over the 5 repeats per engine and operation, grouped by `run_label` and `engine`. Seed 20240601, Python 3.12.7, `macOS-10.16-x86_64-i386-64bit`. "Before" is `phase2-before-rerun-quiet` (engine_version `afd5ded`), "after" is `phase2-after-legal-moves-speedup` (bitboard rows have engine_version `afd5ded-dirty`, because the change was not committed yet). Times are `microseconds_per_call`.

| Operation | Bitboard before (us) | Bitboard after (us) | Speedup before/after | List reference, before run (us) | List reference, after run (us) |
|---|---|---|---|---|---|
| move | 1.064 | 1.073 | 0.99x | 4.634 | 4.634 |
| legal_moves | 4.815 | 1.109 | 4.34x | 18.720 | 18.992 |
| is_game_over | 4.826 | 0.224 | 21.59x | 18.866 | 19.017 |

`move` was not changed, so its 0.99x is measurement noise. After the change, bitboard `legal_moves` is 17.1x and `is_game_over` 85.1x faster than the list reference in the after run (18.992 / 1.109 and 19.017 / 0.224).

Bot performance: `results/` holds no bot results yet. Score, max tile and 2048 reach rate for RandomBot and CornerBot come in Phase 5 (100 games per bot). A 10-game smoke run was done but not saved, so no numbers from it are quoted here.

## Surprises

- The first "before" run (`phase2-before-legal-moves-speedup`) was slow for unchanged code, because other agents were running at the same time. Bitboard medians (same CSV): `move` 1.411 us, `legal_moves` 6.189 us, `is_game_over` 6.226 us. Against the Phase 1 run (`phase1-baseline`: 1.164, 5.335, 5.333 us) that is +21%, +16% and +17%. Against the quiet rerun (1.064, 4.815, 4.826 us) it is +33%, +29% and +29%. The list reference in that noisy run was only about 6% slower (4.903 vs 4.634 us for `move`), so the noise was not uniform. The "before" was therefore re-measured back to back with the "after" run on a quiet machine, using a worktree of the Phase 1 commit (that setup is not recorded in the CSV). The noisy rows stay in the CSV under their own label and are not used in the table.
- `is_game_over` gains much more (21.6x) than `legal_moves` (4.3x) because it exits on the first legal move. `legal_moves` must find all legal directions, so it always transposes and checks all four. The benchmark boards come from random play, where most positions have a horizontal move, so the `is_game_over` number is optimistic for near-terminal boards, where it would have to check all four directions.

## Open questions

- Is `legal_moves` now cheap enough for expectimax? It costs about 1.03x a `move` call (1.109 / 1.073 us). To be measured in Phase 4 against the 100 ms budget.
- Should the benchmark also include near-terminal boards, so the `is_game_over` number is not optimistic?
- Should benchmark runs be isolated from other work by default (for example, no other agent running during a benchmark)?
