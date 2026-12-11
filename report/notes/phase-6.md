# Phase 6 Lab Note: heuristic ablation and depth comparison

## What we built

- `src/` (no change to search or heuristic code):
  - `LookaheadBot(..., name=None)`: optional name override.
  - `src/bots/registry.py`: `ABLATION_VARIANTS` (variant -> `Weights`). `make_bot("lookahead-{d}:{variant}")` builds the bot. `BOT_NAMES` is unchanged.
  - `runner.play_game(..., record_boards=False)`: stores the board before each move.
- `experiments/phase6_ablation.py` (resumable; subcommands `run`, `timing`, `summarize`) and `experiments/phase6_stats.py` (exact McNemar test, fixed-seed paired bootstrap, Holm correction).
- Variants (weight 0 switches a term off; other weights stay at empty 270, monotonicity 47, smoothness 30, corner 2000):

| Variant | Weights changed |
|---|---|
| `full` | none (Phase 5 bots) |
| `no-empty`, `no-mono`, `no-smooth`, `no-corner` | that one weight set to 0 |
| `only-mono` | empty, smoothness, corner = 0 |
| `only-mono-corner` | empty, smoothness = 0 |
| `no-mono-corner` | monotonicity, corner = 0 |
| `corner-20000`, `corner-200000` | corner weight 20000 / 200000 |

(Source: `ABLATION_VARIANTS` in `src/bots/registry.py`.)

## Method and why

- Leave-one-out ablation: remove one heuristic term at a time at depths 1, 2 and 3, on seeds 0-99, paired by seed with the `full` bot. Pairing removes game-to-game luck from the comparison.
- Statistics: paired score difference with a paired bootstrap 95% CI (10,000 resamples, seed 20261211). 2048 reach compared with an exact McNemar test on the discordant pairs. Holm correction over the 12 leave-one-out comparisons (4 variants x 3 depths; `in_holm_family` in `results/phase6_paired.csv`).
- Pre-registered corner test (Phase 3 suspicion: the corner term is nearly redundant given monotonicity; PLAN.md):
  - T1 mechanism: 5,000 boards sampled (seed 6) from a pool of 47,972 boards of `full` depth-3 games, seeds 0-19. Measures how often `full` and `no-corner` choose different moves, and how often `corner_term` differs between root children.
  - T2 outcome: `full` vs `no-corner`, depths 1 and 3 on seeds 0-99, depth 2 on seeds 0-499.
  - T3 overlap: `only-mono` vs `only-mono-corner`, and the counter-test `no-mono` vs `no-mono-corner` (depths 1 and 2, seeds 0-99).
  - T4 scale: corner weight 0 / 2000 / 20000 / 200000 at depth 2, seeds 0-499.
  - Decision rule fixed before the data: "ineffective" if agreement >= 99% at every depth AND McNemar p >= 0.05 AND the paired score CI contains 0; "useful" if `full` is significantly better; "harmful" if `no-corner` is significantly better.

## Setup and provenance

- Outcome runs were 6 parallel processes under `caffeinate -i`: 4 depth-3 ablation variants, depth-3 `full` seeds 0-19 with board recording, and one process for all depth 1-2 runs. Their timing columns are not comparable (`timing_comparable = False` in `results/phase6_games.csv` and `results/phase6_summary.csv`).
- Timing comparison comes only from the separate sequential timing run: depth 3, seeds 0-9, 5 variants back to back, quiet machine, 2026-12-11 22:11-22:22 (`results/phase6_timing.csv`, `results/phase6_timing_games.csv`).
- Depth-3 `full` seeds 20-99 come from Phase 5 rows (`n_phase5_rows` = 80 in `results/phase6_summary.csv`; `source` column in `results/phase6_games.csv`). Seeds 0-19 were replayed in Phase 6 and match Phase 5 exactly (checks below).
- Python 3.12.7, `macOS-10.16-x86_64-i386-64bit`, date 2026-12-11.
- Provenance caveat: the CSV `git_commit` column says `74e8a5c` (the Phase 5 commit). At run time the Phase 6 changes were not committed (src: `name` parameter, ablation registry, `record_boards`; tests, experiment scripts). Search and heuristic code are unchanged from `74e8a5c`.
- Checks (`results/phase6_checks.csv`, no row with `ok = False`): completeness (3,900 expected (bot, seed) pairs, 0 missing); `full` depth 1 and 2 seeds 0-99 and depth 3 seeds 0-19 match `results/phase5_games.csv` exactly in score, max tile and moves (220 rows, my count); reruns of seeds 0, 1 and 2 are identical for every variant at depths 1-2 and, via the timing run, at depth 3; timing-run games for seeds 3-9 equal the outcome-run games.
- Wilson lower bound for 0/100 is stored as 3.47e-18 (floating-point noise; it is 0).

## Results

Sources: `results/phase6_summary.csv` (per-variant outcomes), `results/phase6_paired.csv` (paired tests). "Reach" is games with max tile >= 2048 out of 100 (depth 1: 0 for every variant).

### Variant x depth (seeds 0-99): mean score and 2048 reach

| Variant | d1 score | d1 reach | d2 score | d2 reach | d3 score | d3 reach |
|---|---|---|---|---|---|---|
| full | 4671.40 | 0 | 25293.80 | 61 | 46674.88 | 91 |
| no-empty | 4507.32 | 0 | 25608.76 | 55 | 43267.24 | 84 |
| no-mono | 4070.48 | 0 | 13494.60 | 11 | 20732.48 | 33 |
| no-smooth | 3940.08 | 0 | 23632.52 | 46 | 49518.56 | 91 |
| no-corner | 4643.20 | 0 | 26611.32 | 58 | 52968.76 | 90 |

Extra variants (depths 1 and 2 only, same file): `only-mono` 3689.04 / 21013.20 (reach 0 / 34), `only-mono-corner` 3673.04 / 20061.24 (0 / 35), `no-mono-corner` 2817.12 / 11312.44 (0 / 2).

4096 rate at depth 3: `full` 0.38, `no-empty` 0.38, `no-mono` 0.0, `no-smooth` 0.49, `no-corner` 0.54. At depth 3, games ending at 8192 (my reading of the `n_max_tile_8192` column): `full` 1, `no-smooth` 1, `no-corner` 2.

### Depth-2 to depth-3 gain per variant (my subtraction of the table above)

| Variant | Score gain | Reach gain (games out of 100) |
|---|---|---|
| full | +21381.08 | +30 |
| no-empty | +17658.48 | +29 |
| no-mono | +7237.88 | +22 |
| no-smooth | +25886.04 | +45 |
| no-corner | +26357.44 | +32 |

Every variant gains from depth 3. The gain is smallest without monotonicity (+7237.88) and largest without smoothness or without the corner term.

### Leave-one-out against `full` (paired, seeds 0-99, `results/phase6_paired.csv`)

Score difference = `full` minus variant; positive means `full` is better. CI is the paired bootstrap 95% CI (not adjusted for multiple comparisons). Reach is `full` / variant; p is the exact McNemar p, Holm-adjusted p in brackets.

| Depth | Removed | Score diff (CI) | Reach | McNemar p (Holm) |
|---|---|---|---|---|
| 1 | empty | +164.08 (-311.0, 629.0) | 0 / 0 | 1.0 (1.0) |
| 1 | mono | +600.92 (-23.4, 1194.2) | 0 / 0 | 1.0 (1.0) |
| 1 | smooth | +731.32 (254.2, 1215.9) | 0 / 0 | 1.0 (1.0) |
| 1 | corner | +28.20 (-97.2, 160.8) | 0 / 0 | 1.0 (1.0) |
| 2 | empty | -314.96 (-3879.5, 3272.6) | 61 / 55 | 0.488 (1.0) |
| 2 | mono | +11799.20 (8940.7, 14606.5) | 61 / 11 | 8.14e-13 (8.95e-12) |
| 2 | smooth | +1661.28 (-1814.1, 5035.5) | 61 / 46 | 0.0357 (0.357) |
| 2 | corner | -1317.52 (-4515.2, 1887.8) | 61 / 58 | 0.766 (1.0) |
| 3 | empty | +3407.64 (-1887.2, 8865.8) | 91 / 84 | 0.210 (1.0) |
| 3 | mono | +25942.40 (21602.4, 30380.9) | 91 / 33 | 2.08e-14 (2.50e-13) |
| 3 | smooth | -2843.68 (-8365.1, 2673.6) | 91 / 91 | 1.0 (1.0) |
| 3 | corner | -6293.88 (-12098.9, -574.8) | 91 / 90 | 1.0 (1.0) |

- Per depth: monotonicity is the only term whose removal clearly hurts 2048 reach, at depth 2 (Holm p 8.95e-12) and at depth 3 (Holm p 2.50e-13). At depth 1 nothing reaches 2048, so McNemar has nothing to test; the no-mono score CI just includes 0 (-23.4 to 1194.2).
- No other term has a significant 2048 effect after Holm correction at any depth. At depth 2, removing smoothness has raw p = 0.0357, which does not survive Holm (0.357).
- Depth 1 only: removing smoothness lowers the score by 731.32 with a CI that excludes 0 (unadjusted). At depth 3 the sign is reversed (no-smooth 2843.68 higher, CI contains 0).

### Corner decision rule (`results/phase6_corner_verdict.csv`)

| Criterion | Result |
|---|---|
| Decision agreement >= 99% (T1, 5,000 boards) | d1 1.0000 (0 disagree), d2 0.9994 (3), d3 0.9982 (9): met |
| McNemar p >= 0.05 | d1 p=1 (reach 0 / 0), d2 p=0.766 (61 vs 58), d3 p=1 (91 vs 90), d2 on 500 seeds p=1 (293 vs 294): met |
| Paired score CI contains 0 | d1 [-97.2, 160.8] yes, d2 [-4515.2, 1887.8] yes, d2 500 seeds [-2129.8, 586.9] yes, **d3 [-12098.9, -574.8] no** |
| Verdict | `harmful: no-corner significantly better in at least one test, full in none` |

The mechanical verdict is "harmful", only because of one criterion: the depth-3 paired score CI (seeds 0-99, no-corner better by 6293.9) lies entirely below 0. All other criteria held.

Caveats on that verdict (not part of the rule):
- The CI is unadjusted, and it is one of many comparisons in this phase (12 leave-one-out comparisons plus the corner tests).
- The larger test at depth 2, on 500 seeds, shows no difference (score -746.4, CI [-2129.8, 586.9], reach 293 vs 294).
- At depth 3, 2048 reach is 91 vs 90. The difference sits in the score and in the 4096 rate (0.38 for `full`, 0.54 for `no-corner`; 4096 rate is not tested). Under the project goals (2048 reach first), the data do not separate the two bots.
- Depth 3 was run on 100 seeds only.

### T1 mechanism (`results/phase6_corner_agreement.csv`, 5,000 boards)

- `full` and `no-corner` choose the same move on 100% of boards at depth 1, 99.94% at depth 2 and 99.82% at depth 3 (disagreements: 0, 3 and 9 boards).
- All disagreements are on boards with 6 or more empty cells (depth 2: 3 of 905 such boards, depth 3: 9 of 905). Boards with 0-5 empty cells: 0 disagreements at all depths. The 12 disagreement boards are in `results/phase6_corner_disagreements.csv`.
- `corner_term` differs between root children on 48.8% of boards (2442 of 5000), so the term is not constant, yet it rarely changes the decision. The chosen child of `full` has `corner_term = 1` on 99.6% of boards (4980 of 5000). This supports the Phase 3 redundancy explanation: monotonicity already puts the largest tile in a corner.

### T3 overlap with monotonicity (paired, seeds 0-99, not in the Holm family)

| Comparison | Depth | Score diff A - B (CI) | Reach A / B | McNemar p |
|---|---|---|---|---|
| only-mono-corner (A) vs only-mono (B) | 1 | -16.00 (-108.0, 77.4) | 0 / 0 | 1.0 |
| only-mono-corner (A) vs only-mono (B) | 2 | -951.96 (-3251.4, 1265.6) | 35 / 34 | 1.0 |
| no-mono (A) vs no-mono-corner (B) | 1 | +1253.36 (794.1, 1734.9) | 0 / 0 | 1.0 |
| no-mono (A) vs no-mono-corner (B) | 2 | +2182.16 (453.0, 4016.4) | 11 / 2 | 0.0225 |

With monotonicity on, adding the corner term changes nothing detectable. With monotonicity off, the corner term helps. Here `no-mono` keeps the corner term (weights empty, smoothness, corner) and `no-mono-corner` drops it, so the corner term is worth 1253 points at depth 1 and 2182 at depth 2, with 2048 reach 11 vs 2 at depth 2 (McNemar p = 0.022). So the corner term has an effect of its own, and it looks redundant only when monotonicity is present.

### T4 corner weight sweep (depth 2, seeds 0-499, `results/phase6_corner_sweep.csv`, `results/phase6_paired.csv`)

| Corner weight | Mean score | 2048 reach (of 500) |
|---|---|---|
| 0 | 27189.92 | 294 |
| 2000 | 26443.54 | 293 |
| 20000 | 26266.54 | 279 |
| 200000 | 26042.83 | 286 |

`full` (2000) vs 20000: score +177.0 (CI -1308.1 to 1623.3), McNemar p = 0.324. `full` vs 200000: +400.7 (CI -1331.8 to 2089.7), p = 0.688. The weights do not differ on 500 seeds. Nothing is adopted.

### Time per move at depth 3 (sequential timing run, seeds 0-9, `results/phase6_timing.csv`)

| Variant | Total moves | Mean ms/move | Median | p95 | Max | Moves over 100 ms | Reach 2048 (of 10) |
|---|---|---|---|---|---|---|---|
| full | 23546 | 6.276 | 5.810 | 13.071 | 61.852 | 0 | 10 |
| no-empty | 21592 | 5.416 | 4.769 | 12.349 | 19.512 | 0 | 10 |
| no-mono | 10059 | 7.936 | 7.922 | 14.171 | 56.319 | 0 | 2 |
| no-smooth | 25625 | 4.985 | 4.416 | 11.208 | 44.440 | 0 | 9 |
| no-corner | 33422 | 5.381 | 4.811 | 11.784 | 45.409 | 0 | 10 |

All variants are far below 100 ms. Per-move time also depends on how long and how open the games are (no-mono games are short: 10059 moves for 10 games), so the per-variant means are not a clean cost-per-term measure. The `full` row, 6.276 ms on seeds 0-9, is close to the 6.572 ms pooled in Phase 5 over seeds 0-99 (different seed sets).

In the parallel outcome runs a few depth-3 moves exceeded 100 ms (1 for no-corner, 1 for no-empty, 2 for no-mono, 2 for no-smooth in `results/phase6_summary.csv`). Those runs shared the machine, so the numbers are not comparable; the sequential run has 0 such moves in 5 x 10 games.

## Surprises

- The corner term, which the Phase 3 note suspected to be redundant, came out "harmful" under the pre-registered rule, but through a single depth-3 CI. At depth 2 on 500 seeds the same comparison is flat. The data show that the rule's verdict and the practical picture differ here.
- Without monotonicity the corner term matters (T3), yet with it the corner term never changes more than 0.18% of decisions (T1). The two together fit the redundancy explanation.
- Smoothness has a different sign at depth 1 (full better by 731) and depth 3 (no-smooth higher by 2844, CI contains 0).
- Depth 3 helps every variant, but least without monotonicity (+7237.88).
- The corner-less depth-3 bot scores higher on average (52968.76 vs 46674.88), with nearly the same 2048 reach (90 vs 91).

## Open questions

- Phase 7: does dropping the corner term (or smoothness) improve the score? This needs more seeds and a tuning protocol; nothing is adopted in Phase 6.
- Is the depth-3 `full` vs `no-corner` difference (score and 4096 rate) real? Test with more seeds at depth 3 (paired), and include the 4096 rate as an outcome.
- Do the weights for `empty` (270) and monotonicity (47) stay good when smoothness and corner are changed?
- Is the 12-comparison Holm family the right correction for the corner tests as well? The corner depth-3 CI is unadjusted.
- The timing run covers 10 seeds per variant only; per-term cost at equal positions was not measured.
