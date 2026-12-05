# Roadmap

Optimization goals, in order: 2048 reach rate, average score, max tile, time per move (must stay under 100 ms).

Each phase: commander plans → user approves → `coder` implements → `tester` tests → `report-writer` writes the lab note `report/notes/phase-N.md` and returns the `report/report.md` update as text → commander reviews it and writes it into `report/report.md` → commit → summary.

Lab note contents: what we built, which algorithm and why, results with numbers from `results/`, surprises, open questions.

| # | Phase | Status |
|---|-------|--------|
| 1 | Game engine: 4x4 board, slide/merge rules, random 2 (90%) / 4 (10%) spawns, score, game-over check, seedable RNG | Done |
| 2 | Baseline bots: random bot and a simple corner-strategy bot | Done |
| 3 | Heuristic evaluation: empty tiles, monotonicity, smoothness, max tile in corner | Not started |
| 4 | Expectimax bot with depth 1–3 | Not started |
| 5 | Experiments: 100 games per bot with fixed seeds; log score, max tile, moves and time per move to CSV in `results/` | Not started |
| 6 | Ablation: turn heuristics off one by one; compare expectimax depths | Not started |
| 7 | Improvement loop: `researcher` proposes, `coder` implements, `experiment-runner` tests against the previous best bot with the same seeds | Not started |
| 8 | Report: `report-writer` drafts the final `report/report.md` text with results and plots; commander reviews and writes it | Not started |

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
