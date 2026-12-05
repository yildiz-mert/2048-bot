# 2048 Bot – Project Rules

## Language
- Everything in this repo is in English: code, comments, docstrings, docs, notes, reports and commit messages.

## Roles
- The main session (Opus 5.5) is the commander: it plans and delegates, and does not write code in `src/` itself.
- `coder` is the only agent that edits `src/`.
- `tester` writes tests in `tests/` and runs them after every change to `src/game` or `src/bots`.
- `experiment-runner` writes scripts in `experiments/` and results in `results/`.
- `researcher` writes only `research/notes.md`.
- `report-writer` writes only `report/`.

## Workflow
- Follow the roadmap in `PLAN.md` phase by phase.
- Before each phase, show the user the detailed plan for that phase and wait for approval.
- After `coder` finishes, `tester` writes and runs tests. A phase is finished only when its tests pass.
- Commit each finished phase, then give the user a short summary.

## Git
- Never add a `Co-Authored-By` line (or any other AI attribution) to commits or pull requests.
- Always ask the user before pushing.

## Environment
- Python virtual environment: `source .venv/bin/activate`.
- Run tests with `python -m pytest -q tests/`.
- All randomness must be seedable; experiments use fixed, recorded seeds.

## Optimization goals (in order)
1. 2048 reach rate
2. Average score
3. Max tile
4. Time per move (must stay under 100 ms)
