# Roadmap

Optimization goals, in order: 2048 reach rate, average score, max tile, time per move (must stay under 100 ms).

Each phase: commander plans → user approves → `coder` implements → `tester` tests → commit → summary.

| # | Phase | Status |
|---|-------|--------|
| 1 | Game engine: 4x4 board, slide/merge rules, random 2 (90%) / 4 (10%) spawns, score, game-over check, seedable RNG | Planned |
| 2 | Baseline bots: random bot and a simple corner-strategy bot | Not started |
| 3 | Heuristic evaluation: empty tiles, monotonicity, smoothness, max tile in corner | Not started |
| 4 | Expectimax bot with depth 1–3 | Not started |
| 5 | Experiments: 100 games per bot with fixed seeds; log score, max tile, moves and time per move to CSV in `results/` | Not started |
| 6 | Ablation: turn heuristics off one by one; compare expectimax depths | Not started |
| 7 | Improvement loop: `researcher` proposes, `coder` implements, `experiment-runner` tests against the previous best bot with the same seeds | Not started |
| 8 | Report: `report-writer` fills `report/report.md` with results and plots | Not started |

## Phase details

Detailed plans are added here once the user approves them.
