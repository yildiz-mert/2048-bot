# Phase 5 Lab Note: 100-game comparison of all bots

## What we built

- `src/bots/runner.py` (extension, no change to search or heuristic code):
  - `play_game(..., record_times=False)`. With `record_times=True`, `GameRecord.move_times_ms` holds every per-move `choose_move` time in ms. Default is `None`, so default behaviour is unchanged.
  - New field `GameRecord.first_move_to_tile`: an immutable tuple of `(tile, move)` pairs for 512, 1024 and 2048. The move is the move number at which the tile was first reached, or `None` if never. `dict(record.first_move_to_tile)` gives a mapping.
- `experiments/phase5_compare.py`: plays seeds 0-99 for `random`, `corner`, `lookahead-1`, `lookahead-2` and `lookahead-3` (the `random` bot seed equals the game seed). It is resumable (one row appended per finished game, finished (bot, seed) pairs are skipped) and writes four files:
  - `results/phase5_games.csv`: one row per game (score, max tile, moves, ms/move mean, median, p95, max, moves over 100 ms, move at which 512/1024/2048 were reached, date, Python version, platform, git commit).
  - `results/phase5_move_times.csv.gz`: raw per-move times, columns `bot,seed,move,ms`, no header row. The per-bot ms/move statistics in the summary are computed over all moves pooled, not as averages of per-game values.
  - `results/phase5_summary.csv`: per-bot statistics (below).
  - `results/phase5_checks.csv`: the consistency checks.
- `lookahead-4` is not in the comparison: it was 130.52 ms mean in Phase 4 (`results/lookahead_timing.csv`), above the budget.

## Setup

- Seeds 0-99 for every bot, 500 games in total. One Python process, sequential, on a quiet machine with no other agent running, under `caffeinate -i`. Python 3.12.7, `macOS-10.16-x86_64-i386-64bit`, date 2026-12-11 (from the CSV columns).
- No `max_moves` cap was used (the script calls `play_game` without it), so every game ran to game over.
- Score: mean, median, sample standard deviation (ddof = 1) and a 95% percentile bootstrap CI of the mean (10,000 resamples, numpy generator seed 20261211).
- Reach rates: 2048 rate with a Wilson 95% CI, plus 1024 and 4096 rates (a game counts as reached when its max tile is at least that tile). The summary has no CI for the 1024 and 4096 rates.
- Timing: ms/move over all moves of all 100 games of a bot (mean, median, p95, max) and the number of moves over 100 ms.
- Provenance caveat: the CSV `git_commit` column says `560f369` (the Phase 4 commit). At run time the runner change was NOT yet committed (git status then showed `src/bots/runner.py` and `tests/test_runner.py` modified). The code that produced these results is the one in the Phase 5 commit, not in `560f369`. The search and heuristic code are the same as in `560f369`.
- Wilson lower bound for 0/100: the CSV stores 3.47e-18. That is floating-point noise and the true value is 0. In the tables below it is written as 0.

## Results

Sources: `results/phase5_summary.csv` (all tables), `results/phase5_games.csv` (seed-level facts), `results/phase5_checks.csv`.

### Score (100 games each, seeds 0-99)

| Bot | Mean score | 95% bootstrap CI of mean | Median score | Std score |
|---|---|---|---|---|
| random | 1084.72 | 980.28 - 1195.44 | 1032.0 | 545.11 |
| corner | 2590.84 | 2365.12 - 2822.84 | 2610.0 | 1178.78 |
| lookahead-1 | 4671.40 | 4324.91 - 5022.84 | 4512.0 | 1778.77 |
| lookahead-2 | 25293.80 | 23000.43 - 27685.35 | 25322.0 | 12162.94 |
| lookahead-3 | 46674.88 | 42765.68 - 50739.31 | 40322.0 | 20301.52 |

The mean-score CIs of neighbouring bots do not overlap in this table. Ratios of the means (my division): `lookahead-1` / `corner` = 1.80, `lookahead-2` / `lookahead-1` = 5.41, `lookahead-3` / `lookahead-2` = 1.85. The `lookahead-3` mean (46674.88) is above its median (40322.0), which fits the long upper tail of 4096 games; the mean is not the typical game.

### Reach rates

| Bot | Reached 2048 | 2048 rate | Wilson 95% CI | 1024 rate | 4096 rate |
|---|---|---|---|---|---|
| random | 0 / 100 | 0.00 | 0 - 0.0370 | 0.00 | 0.00 |
| corner | 0 / 100 | 0.00 | 0 - 0.0370 | 0.00 | 0.00 |
| lookahead-1 | 0 / 100 | 0.00 | 0 - 0.0370 | 0.00 | 0.00 |
| lookahead-2 | 61 / 100 | 0.61 | 0.512 - 0.700 | 0.89 | 0.07 |
| lookahead-3 | 91 / 100 | 0.91 | 0.838 - 0.952 | 0.99 | 0.38 |

The count "reached 2048" is the 2048 rate times 100 (my conversion), and it equals the sum of the histogram columns for 2048 and above (`lookahead-2`: 54 + 7; `lookahead-3`: 53 + 37 + 1). The Wilson intervals of `lookahead-2` and `lookahead-3` do not overlap. The three bots without search have an upper bound of 3.7% for the 2048 rate; with 0 of 100 this is what 100 games can exclude, not a measured rate.

Median move at which 2048 was first reached (games that reached it only): `lookahead-2` 1064.0 (61 games), `lookahead-3` 1070.0 (91 games). The two numbers are close; the subsets differ, since `lookahead-2` only counts the games that got there.

### Max-tile histogram (games per max tile)

| Bot | 32 | 64 | 128 | 256 | 512 | 1024 | 2048 | 4096 | 8192 |
|---|---|---|---|---|---|---|---|---|---|
| random | 8 | 40 | 44 | 8 | 0 | 0 | 0 | 0 | 0 |
| corner | 1 | 9 | 34 | 54 | 2 | 0 | 0 | 0 | 0 |
| lookahead-1 | 0 | 0 | 9 | 54 | 37 | 0 | 0 | 0 | 0 |
| lookahead-2 | 0 | 0 | 0 | 2 | 9 | 28 | 54 | 7 | 0 |
| lookahead-3 | 0 | 0 | 0 | 1 | 0 | 8 | 53 | 37 | 1 |

No game of any bot ended at 8, 16 or 16384 and above (all those columns are 0 in the summary).

### Time per move (all moves pooled, ms)

| Bot | Total moves | Mean | Median | p95 | Max | Moves over 100 ms |
|---|---|---|---|---|---|---|
| random | 11776 | 0.00169 | 0.00167 | 0.00204 | 0.01754 | 0 |
| corner | 22834 | 0.00156 | 0.00154 | 0.00183 | 0.01783 | 0 |
| lookahead-1 | 35788 | 0.01641 | 0.01729 | 0.01879 | 0.05554 | 0 |
| lookahead-2 | 133481 | 0.3942 | 0.3867 | 0.6788 | 9.966 | 0 |
| lookahead-3 | 227923 | 6.572 | 6.059 | 13.939 | 61.349 | 0 |

Every bot has mean, p95 and max under the 100 ms budget, and no move of any bot took more than 100 ms. `lookahead-3` mean per move is 16.7x that of `lookahead-2` (my division). In total, the `lookahead-3` search time over its 100 games is about 25 minutes (227923 moves x 6.572 ms, my calculation; `choose_move` time only). Compared with the Phase 4 smoke runs (`results/phase4_smoke_summary.csv`, 10 games), the pooled means are 0.3942 against 0.4127 ms for `lookahead-2` and 6.572 against 6.2029 ms for `lookahead-3`. The sets of games differ, so this is a rough agreement only.

### Consistency checks (`results/phase5_checks.csv`)

53 rows, all `ok = True`:
- 50 rows `phase4_smoke_match`: for seeds 0-9 and all five bots, score, max tile and number of moves equal `results/phase4_smoke_games.csv` exactly. So the runner change did not alter any game.
- 3 rows `lookahead-3_rerun`: `lookahead-3` replayed on seeds 0, 1 and 2 gives identical score, max tile and moves (36964 / 66812 / 39472 points).

## What the data shows about the Phase 4 `lookahead-2` max-time spike

Phase 4 reported max ms/move for `lookahead-2` of 13.992 in seed 0 and 5.2547 in seed 9 (`results/phase4_smoke_games.csv`), against a smoke p95 of 0.6987.

- Seeds 0 and 9 are the same games in Phase 5 (the checks show identical score and moves). Their per-game max times now are 0.888 and 0.849 ms (`results/phase5_games.csv`). So the same game, played again, did not show the spike.
- Over 100 games, `lookahead-2` has an overall max of 9.966 ms. It sits in one game, seed 53 (that game's max is 9.966 ms; mean 0.437, p95 0.726). Outside seed 53, every other game max in the CSV is below 1.4 ms (the next highest I saw are seed 42 at 1.332 and seed 86 at 1.085). I read this from the per-game column; I did not compute a formal ranking over the raw per-move file.
- The overall max is 14.7x the pooled p95 of 0.6788 ms (my division).
- Zero `lookahead-2` moves were over 100 ms, and the pooled mean is 0.3942 ms.
- `lookahead-3` has a similar single-game pattern: overall max 61.349 ms, in seed 16 (the max column of that row starts with 61., checked against the summary), against a pooled p95 of 13.939 ms. Seed 8 also has a max above 40 ms in the CSV (46.x; I did not look up the exact digits).

So the spike is rare (one game in 100 for `lookahead-2`), it is not tied to a game or position (seed 0 and 9 played identically but without it), and its size varies (13.992, 5.2547, 9.966 ms). The data does not show what causes it. The search is deterministic, so identical games run identical searches, which only tells us that the time difference is not in the positions. I did not look at the raw per-move file for the move index of the spikes, so I do not know if they are one slow move or a few.

## Surprises

- `lookahead-2` is not as safe as the 10-game smoke test suggested: 61 of 100 reach 2048 (smoke 6 of 10, same seeds 0-9 are inside the 100), and 11 games end below 1024 (2 at 256, 9 at 512). Two of them, seeds 19 and 36, ended at 256 with scores 4952 and 3616 (`results/phase5_games.csv`), which is the range of `lookahead-1`.
- `lookahead-3` reached 2048 in 91 of 100 games and 4096 in 38 (37 at 4096 and 1 at 8192). Nine games ended below 2048 (1 at 256, 8 at 1024). The smoke result of 10 of 10 was higher than the 100-game rate of 0.91.
- The two expectimax bots differ little in the median move at which 2048 is first reached (1064.0 against 1070.0). `lookahead-3` gains mainly after 2048: 37 games at 4096 against 7.
- `lookahead-3` mean score is much above its median, because of the games that went to 4096 and beyond.
- Costs stay far below 100 ms for all bots in 500 games, and the in-game `lookahead-3` mean (6.572 ms) is again below the Phase 4 pool mean (9.787 ms), as the Phase 4 note expected; the in-game bucket distribution was still not measured.

## Open questions

- `lookahead-3` is at 91 of 100 and under 100 ms per move. Would `lookahead-4` (130.52 ms mean over 32 boards in Phase 4) lift the rate further, and can it be made affordable (adaptive depth, faster code)? Not tested.
- What causes the rare single-move time spikes? Next step would be to find the move index in `results/phase5_move_times.csv.gz` and the board there. Not done here; Phase 5 plan says "reported, not investigated".
- Which games fail? 9 `lookahead-3` and 39 `lookahead-2` games did not reach 2048. Are the failures about the heuristic weights (smoothness 30 and corner 2000 are untuned guesses), about the `GAME_OVER_VALUE` scale, or about search depth? Phase 6 (ablation) and Phase 7 (tuning) should address this.
- 100 games per bot gives a Wilson interval about 0.19 wide for `lookahead-2` (0.512 - 0.700) and about 0.11 wide for `lookahead-3` (0.838 - 0.952) (my subtraction). Comparing tuned variants that differ by a few percent will need more games, or paired seeds.
- The timing pool of Phase 4 could be replaced by in-game bucket data from `results/phase5_move_times.csv.gz`, which has the move index but not the number of empty cells. That would need the boards to be replayed.
