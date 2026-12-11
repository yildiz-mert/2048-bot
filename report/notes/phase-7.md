# Phase 7 lab note: replay recorder and browser viewer

## What we built

- `src/viz/replay.py`: a recorder. CLI: `python -m src.viz.replay --bots <name> [<name> ...] --seed N --out <file>.json`. Each bot plays the same seed with `Game(seed)` and `make_bot(name, seed)`, in the same order as `play_game`. All games go into one JSON file. Engine, search and heuristic code are not touched.
- JSON schema (version 1):
  - Top level: `schema_version`, `seed`, `created` (date), `git_commit`, `games`.
  - Per game: `bot`, `seed`, `initial_board`, `final_board`, `final_score`, `max_tile`, `moves`.
  - Boards are 16 tile exponents in cell order `4 * r + c`.
  - Per move: `board` (before the move), `dir`, `tiles` (list of `[from_cell, to_cell, merged]`), `spawn` (`[cell, value]`), `gain`, `score`, `ms` (time of `choose_move` only).
- `viewer/replay.html`: a single file with no external resources.
  - 4x4 grid with rounded tiles and font size by digit count.
  - Slide, merge pop and spawn animations. Animation is skipped above 20 moves/s.
  - Header: bot name, seed, score, move number, max tile, last-move direction, and the think time of the last move in ms.
  - Controls: play/pause, speed 1-60 moves/s, step forward/back, start/end, scrubber. Keys: Space, Left/Right, Home/End.
  - Two games in one file are shown side by side on a shared move counter. A finished game stays on its last board with a "Game over" overlay.

## Design choices and why

- **Tile movements are computed in Python** (`tile_movements`), not in JavaScript. Then pytest can check them against the engine. The viewer only draws what the JSON says.
- **The spawn is found by diffing** the board after `move` with the board after `game.step`. Exactly one empty cell must change, otherwise the recorder raises an error. No engine change was needed.
- **The JSON is loaded by file picker or drag and drop**, because `fetch` does not work under `file://`.
- **The palette is our own** (dark slate background, cool-to-warm tile colours by value), not the palette of the original game.

## Results

Sources: `results/replays/checks.csv`, `results/replays/README.md`, and the test run.

- Example replays (lookahead-2 against lookahead-3, seeds where lookahead-2 misses 2048 and lookahead-3 reaches it per `results/phase5_games.csv`):

| File | Size (bytes) | lookahead-2 | lookahead-3 |
|---|---|---|---|
| `seed1_lookahead-2_vs_lookahead-3.json` | 1,103,850 | score 17,924, max 1024, 1,068 moves | score 66,812, max 4096, 2,987 moves |
| `seed36_lookahead-2_vs_lookahead-3.json` | 570,561 | score 3,616, max 256, 292 moves | score 34,796, max 2048, 1,829 moves |

- `results/replays/checks.csv`: all 4 recorded games match `results/phase5_games.csv` exactly in score, moves and max tile (`match = True` in every row).
- Tests (`tests/test_replay.py`): the full suite had 358 passed in about 50 s. There are 50 new tests. 48 of them run in about 2.4 s. The 2 slow `lookahead-3` tests take about 28 s.
- The tests cover tile movements on hand-built boards and on random boards against `move`, max-tile boards, the schema, cumulative score, the spawn, replay of the recorded boards through the engine, determinism apart from `ms`, `created` and `git_commit`, agreement with `play_game` and with `phase5_games.csv`, and the CLI.

## Surprises

Two expectations in the first draft of the tests were wrong, not the code. For the row `[2,0,2,2]` moved RIGHT, and for a column moved DOWN, the correct movements follow the engine rule (merging starts at the side moved toward). The tests were corrected.

## Limitations and open questions

- The HTML viewer has no automated tests and had not yet been checked in a browser when this phase was committed; its JS was only syntax-checked. It is to be checked by hand.
- The `ms` values were recorded on a machine that was not quiet. They are not benchmark data. Timing results stay with `results/phase4_*` and `results/phase6_timing.csv`.
- JSON size is about 0.5 MB per 2,000 moves. Long games make large files, and the viewer loads the whole file into memory.
- Open: the schema has a version field (1) but no migration path. The viewer refuses other versions.
