# Roadmap

**Question:** how much does looking further ahead help a 2048 bot, and what does it cost in time?

I compare bots that look 1, 2 and 3 of their own moves ahead with two simple baselines (random and corner). What counts, in order: how often a bot reaches 2048, average score, max tile, and time per move (mean under 100 ms).

| Phase | What | Status |
|---|---|---|
| 1 | Fast game engine | Done |
| 2 | Baseline bots: random and corner | Done |
| 3 | Board scoring and the 1-move bot | Done |
| 4 | Expectimax bots looking 2 and 3 moves ahead | Done |
| 5 | Main experiment: 100 games per bot, same seeds | Done |
| 6 | Ablation: switch off one scoring term at a time | Done |
| 7 | Replay viewer and live viewer in the browser | Done |
| 8 | Improve the best bot | Next |
| 9 | Final report | Done |

## Decision rule for the corner test (Phase 6)

This was the primary test, and the rule was written before running the experiment. Removing the corner term is compared with the full bot:

- **Ineffective:** the bots agree on at least 99% of moves at every depth, McNemar p >= 0.05, and the paired score CI contains 0.
- **Useful:** the full bot is significantly better.
- **Harmful:** the bot without the corner term is significantly better.

## Ideas for Phase 8

- Repeat the corner test at depth 3 on new seeds (1000-1099).
- Look 4 moves ahead only when the board is nearly full, to stay under 100 ms.
- Tune the scoring weights.

The results are in the [report](report/report.md).
