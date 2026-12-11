# 2048 Bot – Project Rules

## Language
- Everything in this repo is in English: code, comments, docstrings, docs, notes, reports and commit messages.

## Roles
- The main session (Opus 5.5) is the commander: it plans and delegates, and does not write code in `src/` itself.
- `coder` is the only agent that edits `src/`. It also writes the browser viewer in `viewer/`.
- `tester` writes tests in `tests/` and runs them after every change to `src/game` or `src/bots`.
- `experiment-runner` writes scripts in `experiments/` and results in `results/`.
- `researcher` writes only `research/notes.md`.
- `report-writer` writes only `report/notes/`. It never writes `report/report.md`; it returns the proposed `report.md` update as text.
- The main session reviews that text (numbers sourced from `results/`, no invented methods) and writes it into `report/report.md` itself.

## Workflow
- Follow the roadmap in `PLAN.md` phase by phase.
- Before each phase, show the user the detailed plan for that phase and wait for approval.
- After `coder` finishes, `tester` writes and runs tests. A phase is finished only when its tests pass.
- At the end of every phase, `report-writer` writes a short lab note in `report/notes/phase-N.md` (what we built, which algorithm and why, results with numbers from `results/`, surprises, open questions), and returns the update for the matching section of `report/report.md` as text; the main session reviews it and writes it into `report/report.md`.
- Commit each finished phase (including its lab note), then give the user a short summary.

## Git
- Never add a `Co-Authored-By` line (or any other AI attribution) to commits or pull requests.
- Always ask the user before pushing.

## Environment
- Python virtual environment: `source .venv/bin/activate`.
- Run tests with `python -m pytest -q tests/`.
- All randomness must be seedable; experiments use fixed, recorded seeds.
- Run speed benchmarks only when no other agent is working, and compare only runs measured back to back in the same session (a Phase 2 run was up to 33% slower because other agents were busy).

## Main goal
- Compare separate, named lookahead bots (`lookahead-1`, `lookahead-2`, `lookahead-3`, and deeper if they stay under 100 ms per move) against the baselines (`random`, `corner`) on score, max tile, 2048 reach rate and time per move. Each depth is its own named bot in `src/bots/registry.py`. See `PLAN.md` for the lookahead definition.

## Optimization goals (in order)
1. 2048 reach rate
2. Average score
3. Max tile
4. Time per move (must stay under 100 ms)
