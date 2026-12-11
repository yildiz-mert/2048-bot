# Example replays

Side-by-side replays of lookahead-2 vs lookahead-3 on seeds where lookahead-2 misses 2048 and lookahead-3 reaches it (per `results/phase5_games.csv`).

| File | Size (bytes) | Content |
|---|---|---|
| `seed1_lookahead-2_vs_lookahead-3.json` | 1103850 | Seed 1. lookahead-2: score 17924, max 1024, 1068 moves. lookahead-3: score 66812, max 4096, 2987 moves. |
| `seed36_lookahead-2_vs_lookahead-3.json` | 570561 | Seed 36. lookahead-2: score 3616, max 256, 292 moves. lookahead-3: score 34796, max 2048, 1829 moves. |
| `checks.csv` | 449 | Per-game comparison of replay score, moves and max tile with `results/phase5_games.csv`. All 4 games match exactly. |

Generated with `python -m src.viz.replay --bots lookahead-2 lookahead-3 --seed N --out <file>` (N = 1, 36).

## How to view

Open `viewer/replay.html` in a browser, then load a JSON file with the file picker or by drag and drop.
