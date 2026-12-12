# 2048-bot

Bots that play 2048, compared on 2048 reach rate, average score, max tile and time per move.
The main question: how much does looking ahead help? `lookahead-1`, `lookahead-2` and `lookahead-3`
look one, two and three own moves ahead (expectimax over the random tile spawn, with a heuristic
board evaluation at the leaves). They are compared against two baselines: `random` (uniform random
legal move) and `corner` (fixed move priority that keeps the largest tile in a corner).

The full write-up is in [report/report.md](report/report.md).

## Main result (Phase 5)

100 games per bot, seeds 0-99, from `results/phase5_summary.csv`:

| Bot | Reached 2048 (95% Wilson CI) | Mean score | Mean ms per move |
|---|---|---|---|
| `random` | 0% (0-4%) | 1,085 | 0.002 |
| `corner` | 0% (0-4%) | 2,591 | 0.002 |
| `lookahead-1` | 0% (0-4%) | 4,671 | 0.016 |
| `lookahead-2` | 61% (51-70%) | 25,294 | 0.394 |
| `lookahead-3` | 91% (84-95%) | 46,675 | 6.572 |

All bots stay well under the 100 ms per move budget.

## Setup

Python 3.12. From the repo root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Play a game with a bot

Bot names: `random`, `corner`, `lookahead-1`, `lookahead-2`, `lookahead-3`.

```bash
python -c "from src.bots import make_bot, play_game; r = play_game(make_bot('lookahead-2'), seed=0); print(r.score, r.max_tile, r.moves)"
```

Record a replay of one or more bots on the same seed (prints score, max tile and moves):

```bash
python -m src.viz.replay --bots lookahead-2 lookahead-3 --seed 7 --out results/replays/seed7.json
```

## Live viewer and replays

```bash
python -m src.viz.live
```

This serves the viewer at http://127.0.0.1:8048/ and opens it in your browser (options: `--port`,
`--host`, `--no-browser`). There you can watch one or two bots play live, or play yourself with a
bot's suggestion. Stop the server with Ctrl+C.

To view a recorded replay, open `viewer/replay.html` in a browser (no server needed) and load a
replay `.json` file with the file picker or by drag and drop. Example replays are in
`results/replays/`.

## Tests

```bash
python -m pytest -q tests/
```

Skip the slow tests with `python -m pytest -q tests/ -m "not slow"`.

## Layout

```
src/game/      bitboard game engine (moves, spawns, game state)
src/bots/      bots, heuristic evaluation, bot registry, game runner
src/viz/       replay recorder and live play server
viewer/        browser viewer (replay.html)
experiments/   experiment and benchmark scripts
results/       raw results and summaries (CSV), example replays
tests/         pytest tests
report/        report.md and per-phase lab notes
research/      research notes
PLAN.md        project roadmap
```
