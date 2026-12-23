# 2048-bot

How much does looking ahead help in 2048? This project compares five bots: `random`, `corner` (a fixed move priority that keeps the biggest tile in a corner), and three lookahead bots that search 1, 2 and 3 of their own moves ahead. Over 100 games per bot, `lookahead-3` reaches the 2048 tile in 91 games and `lookahead-2` in 61. `random`, `corner` and `lookahead-1` never reach it. Every bot stays under 100 ms per move.

![lookahead-2 vs lookahead-3 on seed 36](docs/demo.gif)

## Results

100 games per bot, seeds 0-99.

| Bot | Reached 2048 (95% CI) | Mean score | Reached 4096 | Mean time per move |
|---|---|---|---|---|
| `random` | 0% (0-4%) | 1,085 | 0% | 0.002 ms |
| `corner` | 0% (0-4%) | 2,591 | 0% | 0.002 ms |
| `lookahead-1` | 0% (0-4%) | 4,671 | 0% | 0.016 ms |
| `lookahead-2` | 61% (51-70%) | 25,294 | 7% | 0.394 ms |
| `lookahead-3` | 91% (84-95%) | 46,675 | 38% | 6.57 ms |

![2048 reach rate per bot](results/figures/reach_2048.png)

## How it works

- The game runs on a bitboard engine: the whole board is one 64-bit integer, and moves use lookup tables.
- `lookahead-d` plans `d` of its own moves. Between two of its moves it averages over the random tile spawn (a 2 with 90%, a 4 with 10%, on a uniformly random empty cell). This is expectimax search.
- At the end of the search, a heuristic scores the board with four terms: empty cells, monotonicity, smoothness and a largest-tile-in-a-corner bonus.
- The search is exact: no pruning and no depth tricks.

| Bot | Own moves | Spawn layers |
|---|---|---|
| `lookahead-1` | 1 | 0 |
| `lookahead-2` | 2 | 1 |
| `lookahead-3` | 3 | 2 |

The formulas and a worked example are in [the math section of the report](report/report.md#the-math-behind-the-lookahead).

## Run it

Python 3.12. From the repo root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Play one game (bots: `random`, `corner`, `lookahead-1`, `lookahead-2`, `lookahead-3`):

```bash
python -c "from src.bots import make_bot, play_game; r = play_game(make_bot('lookahead-2'), seed=0); print(r.score, r.max_tile, r.moves)"
```

Record a replay of two bots on the same seed, then open `viewer/replay.html` in a browser and load the file:

```bash
python -m src.viz.replay --bots lookahead-2 lookahead-3 --seed 7 --out results/replays/seed7.json
```

Watch bots play live, or play yourself with a bot's hints (opens http://127.0.0.1:8048/). The server is for local use only and has no authentication.

```bash
python -m src.viz.live
```

Run the tests (add `-m "not slow"` to skip the slow ones):

```bash
python -m pytest -q tests/
```

## Full report

Method, statistics, ablation and limitations: [report/report.md](report/report.md).

## Layout

```
src/game/      bitboard game engine
src/bots/      bots, heuristic, registry, game runner
src/viz/       replay recorder and live play server
viewer/        browser viewer
experiments/   experiment and benchmark scripts
results/       CSV results, figures, example replays
tests/         pytest tests
report/        report.md
```

## How this was built

I designed the research question and directed the experiments; the code was written with Claude Code under my review. The roadmap is in [PLAN.md](PLAN.md).
