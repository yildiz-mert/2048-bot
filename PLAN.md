# Roadmap

## Main goal

Build separate bots that look ahead different numbers of moves — 1-move, 2-move and 3-move lookahead, and deeper if feasible — and compare how far each one gets: score, max tile, 2048 reach rate, and time per move. Each depth is its own named bot (`lookahead-1`, `lookahead-2`, `lookahead-3`, ...) so the depths can be compared side by side in the experiments and the report, together with the baselines (`random`, `corner`).

Lookahead definition: a depth-d bot looks at d of its own moves. Between two own moves it averages over the random tile spawn (chance node: every empty cell, 2 with p = 0.9, 4 with p = 0.1). After its last own move it evaluates the resulting board with the Phase 3 heuristic, without a further spawn. So `lookahead-1` is greedy (one move, then evaluate), and `lookahead-2` and deeper are expectimax.

Optimization goals, in order: 2048 reach rate, average score, max tile, time per move (must stay under 100 ms).

Each phase: commander plans → user approves → `coder` implements → `tester` tests → `report-writer` writes the lab note `report/notes/phase-N.md` and returns the `report/report.md` update as text → commander reviews it and writes it into `report/report.md` → commit → summary.

Lab note contents: what we built, which algorithm and why, results with numbers from `results/`, surprises, open questions.

| # | Phase | Status |
|---|-------|--------|
| 1 | Game engine: 4x4 board, slide/merge rules, random 2 (90%) / 4 (10%) spawns, score, game-over check, seedable RNG | Done |
| 2 | Baseline bots: random bot and a simple corner-strategy bot | Done |
| 3 | Heuristic evaluation: empty tiles, monotonicity, smoothness, max tile in corner; `lookahead-1` bot | Done |
| 4 | Expectimax lookahead bots `lookahead-2`, `lookahead-3`, and deeper if under the 100 ms budget | Done |
| 5 | Experiments: 100 games per bot with fixed seeds; log score, max tile, moves and time per move to CSV in `results/` | Done |
| 6 | Ablation: turn heuristics off one by one; compare lookahead depths | Done |
| 7 | Replay viewer: record a bot's game on a seed to JSON; single-file browser player with animations and side-by-side mode | Done |
| 7b | Live viewer: local stdlib server (`python -m src.viz.live`), live bot games and two-bot races in `replay.html`, human play mode with bot suggestions | Done |
| 8 | Improvement loop: `researcher` proposes, `coder` implements, `experiment-runner` tests against the previous best bot with the same seeds | Not started |
| 9 | Report: `report-writer` drafts the final `report/report.md` text with results and plots; commander reviews and writes it | Done |

## Phase details

Detailed plans are added here once the user approves them.

### Phase 1 – Game engine (approved 2026-12-05)

Representation: 64-bit bitboard, 4 bits per cell holding the tile exponent (0 = empty, 1 = 2, 2 = 4, ...). Left/right moves use row lookup tables over all 65,536 rows; up/down use transpose. Max representable tile is 32768 (documented limit).

- `src/game/board.py` (coder): stateless functions. `Direction(IntEnum)`; row tables built once at import; `move(board, d) -> (new_board, score_gain)`; `legal_moves`, `is_game_over`, `empty_cells`, `count_empty`, `max_tile`, `transpose`, `to_grid`, `from_grid`, `render`.
- `src/game/game.py` (coder): `Game(seed)` with its own `random.Random`; `reset()` places two tiles; `step(d) -> StepResult(moved, score_gain, done)`; `board`, `score`, `moves`, `max_tile`, `done`. Spawn: uniform empty cell, 2 (90%) / 4 (10%).
- `src/game/__init__.py` (coder): public API.
- Rules: each tile merges at most once per move; merging starts from the side moved toward; score += value of each merged tile; an invalid move does not spawn or count; game over when no empty cell and no equal neighbours.
- `tests/` (tester): merge cases in all four directions; cross-check against an independent list-based reference engine (`tests/reference_board.py`) on 10,000 random boards × 4 directions; spawn ratio; seed determinism; invalid move; game over; grid round-trip.
- `experiments/engine_benchmark.py` (experiment-runner): moves per second for the bitboard engine and the list-based reference; results saved to `results/engine_benchmark.csv`.
- Done when: all tests pass, benchmark CSV exists, no new dependencies. Commit: `Phase 1: bitboard game engine with seedable RNG`.

### Phase 2 – Baseline bots (approved 2026-12-05)

- `src/bots/base.py` (coder): `Bot` protocol with `name: str` and `choose_move(board: int) -> Direction`; bots return only legal moves and use their own seeded RNG.
- `src/bots/random_bot.py` (coder): `RandomBot(seed)`, uniform over legal moves.
- `src/bots/corner_bot.py` (coder): `CornerBot`, deterministic priority DOWN > LEFT > RIGHT > UP among legal moves (keeps the max tile in the bottom-left corner).
- `src/bots/runner.py` (coder): `play_game(bot, seed) -> GameRecord` with score, max tile, moves, total time, mean and max time per move.
- Engine speedup (coder): faster `legal_moves` / `is_game_over` via per-row "move changes this row" tables instead of four full moves. Benchmarked before and after by experiment-runner; rows added to `results/engine_benchmark.csv` with an engine-version column.
- `tests/` (tester): bots never make illegal moves over 20 games; seed reproducibility; CornerBot priority; GameRecord correctness; existing engine tests still pass.
- Smoke run: 10 games per bot (full 100-game experiments are Phase 5).
- Lab note `report/notes/phase-2.md` (report-writer); `report/report.md` update drafted by report-writer, reviewed and written by the commander.
- Commit: `Phase 2: random and corner baseline bots`.

### Phase 3 – Heuristic evaluation and `lookahead-1` (approved 2026-12-05)

- Research first (researcher): proposes starting weights for the four heuristic terms, with sources, in `research/notes.md`. The commander reviews them before handing them to the coder.
- `src/bots/heuristics.py` (coder):
  - `evaluate(board: int, weights: Weights) -> float`, the weighted sum of four terms: number of empty cells, monotonicity (tiles increase or decrease in one direction along rows and columns), smoothness (small value differences between neighbouring tiles), and max tile in a corner.
  - Speed: empty cells, monotonicity and smoothness are precomputed per row over all 65,536 rows (like the Phase 1 move tables); columns use the transposed board.
  - `Weights`, a frozen dataclass with one weight per term. A weight of 0 switches its term off completely; Phase 6 ablation builds on this.
- `src/bots/lookahead_bot.py` (coder): `LookaheadBot(depth: int, weights: Weights)` with name `lookahead-{depth}`. Phase 3 implements depth 1 only: for each legal move, evaluate the board after the move (no spawn) and pick the best; ties are broken deterministically. The class is designed so Phase 4 adds depth >= 2 (expectimax with chance nodes) without changing its interface.
- `src/bots/registry.py` (coder): named bots for experiments and the report: `make_bot(name: str, seed: int | None = None) -> Bot` and `BOT_NAMES`, covering `random`, `corner` and `lookahead-1` (Phase 4 adds `lookahead-2`, `lookahead-3`, ...).
- `tests/` (tester): each heuristic term on hand-built boards; the table-based `evaluate` against a naive grid-based computation on 10,000 random boards; a weight of 0 removes its term exactly; `lookahead-1` only makes legal moves, picks the move with the best evaluation, and is deterministic; registry names map to the right bots.
- `experiments/` (experiment-runner): `evaluate` speed benchmark on a quiet machine, saved to `results/eval_benchmark.csv`; 10 smoke games of `lookahead-1` (full 100-game experiments are Phase 5).
- Lab note `report/notes/phase-3.md` (report-writer); `report/report.md` update drafted by report-writer, reviewed and written by the commander.
- Commit: `Phase 3: heuristic board evaluation and lookahead-1 bot`.

### Phase 4 – Expectimax lookahead bots (approved 2026-12-11)

- Algorithm (follows the lookahead definition above): max node = own move over legal directions; chance node = every empty cell with equal probability, tile 2 (p = 0.9) or 4 (p = 0.1); leaf = `evaluate(board, weights)` after the last own move, without a spawn. A node after a spawn with no legal move gets `GAME_OVER_VALUE = -1e9`. Root keeps the Phase 3 tie-break order; no score gain is added. `lookahead-1` behaviour is unchanged.
- Exact search only for `lookahead-2` and `lookahead-3`: no probability pruning. Allowed speedups are those that do not change the result: a transposition table keyed by `(board, depth_left)` and cleared on every `choose_move`, leaf `evaluate` caching within one move, `move` plus `new != board` instead of `legal_moves` at inner nodes, bit tricks for empty cells. Pure Python, no new dependencies.
- Time budget: mean time per move < 100 ms; p95 and max are reported only. Expected (estimate, to be measured): `lookahead-2` ~1-2 ms, `lookahead-3` ~10-50 ms mean (single opening moves may exceed 100 ms), `lookahead-4` ~0.5-2 s.
- `lookahead-4` is measured in the timing benchmark only and is NOT registered in this phase.
- `research/notes.md` (researcher): short sourced section on expectimax transposition tables, probability pruning thresholds and game-over values; reviewed by the commander before coding.
- `src/bots/lookahead_bot.py` (coder): expectimax `_search` with chance and max nodes, TT (`use_tt: bool = True` for testing), `GAME_OVER_VALUE`; `NotImplementedError` removed. `src/bots/registry.py` (coder): add `lookahead-2`, `lookahead-3`.
- `tests/` (tester): independent slow reference expectimax (`tests/reference_expectimax.py`, using `reference_board.py`) matched on 300 random boards at depth 2 and 30 at depth 3 (per-root-move values, rel tol 1e-9, same chosen move); hand-built boards (single empty cell gives exactly `0.9·V(2) + 0.1·V(4)`; a trap `lookahead-1` falls into and `lookahead-2` avoids; game-over node gets `GAME_OVER_VALUE`); TT on/off identical on 500 boards; all earlier tests pass; legal moves only over full `lookahead-2` games and a capped `lookahead-3` game; determinism and no TT state across calls; registry names. Suite should stay around a minute; longer tests marked `slow`.
- `experiments/` (experiment-runner, quiet machine): `lookahead_timing.py` -> `results/lookahead_timing.csv` (depths 1-4 on a fixed, seeded board pool bucketed by empty-cell count; mean, median, p95, max; TT on vs off back to back); `smoke_lookahead.py` -> `results/phase4_smoke_games.csv` and `results/phase4_smoke_summary.csv` (10 games each of `lookahead-2` and `lookahead-3`, seeds 0-9, full max-tile histogram including 64 and 128, ms/move mean, p95, max).
- Lab note `report/notes/phase-4.md` (report-writer); `report/report.md` update drafted by report-writer, reviewed and written by the commander.
- Commit: `Phase 4: expectimax lookahead-2 and lookahead-3 bots`.

### Phase 5 – 100-game comparison (approved 2026-12-11)

- Bots: `random`, `corner`, `lookahead-1`, `lookahead-2`, `lookahead-3`. `lookahead-4` is not included (130.5 ms mean in Phase 4, above the budget).
- `src/bots/runner.py` (coder): `play_game(..., record_times: bool = False)`; when on, `GameRecord.move_times_ms` holds every per-move time. New field `GameRecord.first_move_to_tile` with the move number at which 512, 1024 and 2048 were first reached (`None` if never). New fields have defaults; default behaviour is unchanged; search and heuristic code are not touched.
- `tests/` (tester): `move_times_ms` length equals `moves` and its sum matches `total_time_s`; `first_move_to_tile` correct on a hand-built short game, monotone (512 <= 1024 <= 2048), `None` when not reached; `record_times=False` gives the same results as before; all earlier tests pass.
- `experiments/phase5_compare.py` (experiment-runner): seeds 0-99 for every bot (`random` bot seed = game seed); one process, sequential, on a quiet machine with no other agent running, under `caffeinate -i`; resumable (one row appended per finished game, finished (bot, seed) pairs are skipped).
  - `results/phase5_games.csv`: per game bot, seed, score, max tile, moves, ms/move mean, median, p95, max, number of moves over 100 ms, move at which 512/1024/2048 were reached, date, Python version, git commit.
  - `results/phase5_summary.csv`: per bot mean and median score, std, 95% bootstrap CI of the mean (fixed seed); 2048 reach rate with Wilson 95% CI; 1024 and 4096 rates; full max-tile histogram; ms/move over all moves (mean, median, p95, max); moves over 100 ms; median move at which 2048 was reached.
  - Consistency checks: seeds 0-9 must match `results/phase4_smoke_games.csv` scores exactly; 3 `lookahead-3` seeds rerun give identical results.
  - The `lookahead-2` max-time spike from Phase 4 is reported (outliers logged), not investigated.
- Expected run time: about 30-40 min, almost all of it `lookahead-3`.
- Lab note `report/notes/phase-5.md` (report-writer); `report/report.md` update drafted by report-writer, reviewed and written by the commander.
- Commit: `Phase 5: 100-game comparison of all bots`.

### Phase 6 – Ablation and depth comparison (approved 2026-12-11)

Starting point (`results/phase5_summary.csv`): `lookahead-1` 0/100 reach 2048, `lookahead-2` 61/100, `lookahead-3` 91/100. Weights: empty 270, monotonicity 47, smoothness 30, corner 2000.

- Leave-one-out ablation: variants `full`, `no-empty`, `no-mono`, `no-smooth`, `no-corner` (weight 0 for the removed term, others unchanged) at depths 1, 2 and 3, seeds 0-99, paired by seed with Phase 5. `full` results come from Phase 5 (checked by replay).
- Statistics (no new dependencies): paired score difference with a fixed-seed paired bootstrap 95% CI; 2048 reach difference with an exact McNemar test (discordant pairs, `math.comb`); Holm correction over the leave-one-out comparisons. The corner hypothesis is the pre-registered primary test.
- Corner test (Phase 3 suspicion: the corner term is nearly redundant given monotonicity). H0: at the current weight the corner term does not change decisions or outcomes meaningfully.
  - T1 mechanism: on a fixed pool of 5,000 boards (sampled with a fixed seed from `full` depth-3 games, seeds 0-19), the rate at which `full` and `no-corner` choose different moves at depths 1, 2 and 3, and the rate at which `corner_term` differs between root children.
  - T2 outcome: paired `full` vs `no-corner`, depths 1 and 3 on seeds 0-99, depth 2 on seeds 0-499.
  - T3 overlap with monotonicity (depths 1 and 2, seeds 0-99): `only-mono` vs `only-mono-corner`, and the counter-test `no-mono` vs `no-mono-corner`.
  - T4 scale (depth 2, seeds 0-499): corner weight in {0, 2000, 20000, 200000}. Interpretation only; no weight is adopted (tuning is Phase 7).
  - Decision rule, fixed before the data: "ineffective" if decision agreement >= 99% at every depth AND McNemar p >= 0.05 AND the paired score CI contains 0 (reported as "no difference larger than the CI bound", not as equivalence); "useful" if `full` is significantly better; "harmful" if `no-corner` is significantly better.
- Depth comparison: variant x depth table (2048 rate, score, max tile, ms/move) and the depth-2 -> depth-3 gain per variant.
- `src/` (coder): `LookaheadBot(..., name=None)`; `registry.py` gets `ABLATION_VARIANTS` (variant -> `Weights`) and names `lookahead-{d}:{variant}` via `make_bot`, `BOT_NAMES` unchanged; `runner.play_game(..., record_boards=False)` storing the board before each move. Search and heuristic code are not touched.
- `tests/` (tester): ablation names map to the right weights and names; `full` variant plays identically to the plain bot; `record_boards` length and content; McNemar and paired-bootstrap helpers against hand-computed values; all earlier tests pass.
- `experiments/phase6_ablation.py` (experiment-runner), resumable, all runs under `caffeinate -i`:
  - Outcome runs: depth-3 variants in 4 parallel processes; their timing columns are flagged as not comparable.
  - Timing run: separate, sequential, quiet machine, seeds 0-9 per variant at depth 3 (including `full`), measured back to back.
  - Outputs: `results/phase6_games.csv`, `phase6_summary.csv`, `phase6_paired.csv`, `phase6_corner_agreement.csv`, `phase6_corner_sweep.csv`, `phase6_timing.csv`, `phase6_checks.csv`.
  - Checks: `full` depths 1-2 seeds 0-99 and depth 3 seeds 0-19 match `results/phase5_games.csv` exactly; 3 seeds per variant rerun give identical results.
- Expected time: compute about 35-45 min (parallel) plus about 15 min timing run; about 2-2.5 h in total.
- Lab note `report/notes/phase-6.md` (report-writer); `report/report.md` update drafted by report-writer, reviewed and written by the commander.
- Commit: `Phase 6: heuristic ablation and depth comparison` (no push).

### Phase 7 – Replay viewer (approved 2026-12-11)

- `src/viz/replay.py` (coder): CLI `python -m src.viz.replay --bots <name> [<name> ...] --seed N --out results/replays/<file>.json`. One or more bots play the same seed; all games go into one JSON file. Games are played with `Game(seed)` and `make_bot` in exactly the same order as `play_game`, so scores match `results/phase5_games.csv`. Engine, search and heuristic code are not touched.
  - Per move: board before the move (16 exponents), direction, tile movements computed in Python (`[from_cell, to_cell, merged]`), spawn cell and value (found by diffing the post-move board from `move` with the board after `step`; exactly one cell), score gain, total score, `choose_move` time in ms.
  - Metadata: schema version, bot name, seed, final score, max tile, moves, date, git commit; the initial board.
- `viewer/replay.html` (coder, single file, no external resources): loads the JSON by file picker or drag and drop (works under `file://`).
  - Look: 4x4 grid, rounded tiles, our own palette (dark slate background, cool-to-warm tile colours by value, not the original game's palette), font size by digit count.
  - Animation: slide via CSS transforms, merge pop, spawn appear; duration scales with speed, no animation at very high speed.
  - Header: bot name, seed, score (with floating "+N"), move number / total, max tile, last-move direction, time of that move in ms.
  - Controls: play/pause, speed (about 1-60 moves/s), step forward/back, start/end, timeline scrubber; keys Space, Left/Right, Home/End. Step back shows the previous board without animation.
  - Side by side: with two games in the file, both boards advance on a shared move counter; a finished game stays on its last board with a "Game over" overlay; score difference shown.
- `tests/test_replay.py` (tester): JSON schema and metadata; movements applied to the board before give the post-move board (all four directions, hand-built merge cases); spawn lands on exactly one empty cell with value 2 or 4; replaying the record through the engine reproduces every board; score, moves and max tile equal `play_game` and, for seeds 0-2, `results/phase5_games.csv`; recording twice gives identical JSON apart from times; all earlier tests pass. The HTML is checked by hand in a browser.
- `results/replays/` (experiment-runner): pick a seed from `results/phase5_games.csv` where `lookahead-2` misses 2048 and `lookahead-3` reaches it; record both side by side. No speed benchmark.
- Project rules: `coder` also writes `viewer/`.
- Lab note `report/notes/phase-7.md` (report-writer); short "Replay viewer" section in `report/report.md`, drafted by report-writer, reviewed and written by the commander.
- Commit: `Phase 7: replay recorder and browser viewer` (no push).

### Phase 7b – Live viewer (approved 2026-12-12)

- `src/viz/replay.py` (coder): move the `record_game` loop into a `GameStepper` class (`Game(seed)` and `make_bot(name, seed)` in the same order; `step()` returns one move entry in the replay schema). `record_game` uses it; its output is unchanged.
- `src/viz/live.py` (coder): `python -m src.viz.live [--port 8048] [--host 127.0.0.1] [--no-browser]`, standard library only (`ThreadingHTTPServer`, one lock around game state). Endpoints: `GET /` (serves `viewer/replay.html`), `GET /api/bots`, `POST /api/games {bots, seed|null}` (a null seed is drawn with `secrets` and returned), `POST /api/games/<id>/step {n: 1..50}` (next n entries per bot, `null` for a finished game), `GET /api/games/<id>/replay` (replay schema v1). Human mode: `POST /api/human {seed|null, advisor}`, `POST /api/human/<id>/move {dir}`, `GET /api/human/<id>/hint`. The client drives the pace (no background threads). Validation: bot names via `make_bot`, seed in 0..2^32-1, at most 8 open games (oldest evicted), 400/404 on bad requests; no other files served.
- `viewer/replay.html` (coder): unchanged under `file://`; when served by the live server, a live panel (1 or 2 bots, seed or random, start), the same controls and side-by-side race on a shared move counter, cumulative think time per bot, a "thinking…" hint above 150 ms, "Download JSON". Human tab: arrow keys / WASD, illegal moves shake the board, optional advisor arrow, "bot would have played X" and agreement rate. The advisor is a separate bot instance, so hints never change the game.
- Not touched: `src/game`, `src/bots`. No new dependencies, no speed benchmark (live ms values are informational).
- `tests/test_live.py` (tester): `GameStepper` equals `record_game` (except ms) and matches `results/phase5_games.csv` for seeds 0-2; HTTP tests on port 0 (full game equals `record_game`, random seed reproducible, batched equals single steps, finished side returns `null`, `/replay` passes schema validation, 400/404 and game limit); human mode (illegal move changes nothing, hint equals `make_bot(advisor).choose_move`, hints do not change state); `replay.html` has no external URLs; all earlier tests pass. The page is checked by hand.
- Lab note `report/notes/phase-7b.md` (report-writer); short live-mode paragraph in the "Replay viewer" section of `report/report.md`, drafted by report-writer, reviewed and written by the commander.
- Commit: `Phase 7b: live play server and live viewer` (no push).

### Phase 9 – Final report and README (approved 2026-12-23)

Phase 8 (improvement loop) is skipped for now and listed as future work. No new experiments: every number comes from `results/`.

- `README.md` (commander, from report-writer's draft): short showcase without source notes; main result table, `results/figures/reach_2048.png`, a demo GIF slot left as an HTML comment (`docs/demo.gif` does not exist yet), "How it works", run commands, link to the report.
- `report/report.md` (commander, from report-writer's draft): rewritten by question instead of by phase: question, "The math behind the lookahead", experimental method, results, ablation, limitations, future work, appendix. Sources as one short line under each table or figure.
- Math section: expectimax formulas in GitHub math, each followed by a plain explanation; 0.9 / 0.1 spawn odds; worked example on `TRAP_GRID` from `tests/test_lookahead_expectimax.py` (values computed with the project code); every heuristic term with its weight; the 512 inner-cell example (penalty only when the tile is in an inner cell of its line); branching as an approximate estimate 4^d (2E)^(d-1) under a constant-E assumption (merges can add empty cells), not a bound; why depth 3 (`lookahead-4` 130.52 ms mean in `results/lookahead_timing.csv`).
- `experiments/make_figures.py` (experiment-runner): three PNGs in `results/figures/` from existing CSVs only.
- Lab note `report/notes/phase-9.md` (report-writer).
- Checks: figures and every number in the texts compared with the CSVs; full test suite passes.
- One commit: `Phase 9: final report, README and figures` (no push).
