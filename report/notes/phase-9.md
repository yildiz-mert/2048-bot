# Phase 9 lab note: final README and report

## What was done

- Rewrote the README as a short showcase: question and headline, demo placeholder (HTML comment only, `docs/demo.gif` does not exist), main results table, `results/figures/reach_2048.png`, "How it works", run commands, link to the report, layout.
- Rewrote `report/report.md` by question instead of by phase: abstract, the question, the math behind the lookahead, experimental method, results, ablation, limitations, future work, appendix. The old phase-by-phase lab-book report is replaced; the full per-phase detail stays in `report/notes/phase-N.md`.
- Three figures (`results/figures/reach_2048.png`, `max_tile_distribution.png`, `time_per_move_by_depth.png`) are made by `experiments/make_figures.py` from existing CSVs only. No new experiments were run and nothing new was written to `results/`.
- This note and the two texts were drafted by `report-writer`; the main session reviews and writes README.md and report.md.

## Structure decisions

- The user approved a new structure, so the old heading rule (Introduction, Methods, ...) did not apply.
- Source lines: one short italic line under each table or figure instead of provenance paragraphs. Derived numbers are marked "(derived)".
- The math section uses GitHub math (```math blocks and the backtick-dollar inline form), with a plain explanation after every formula. It contains one worked example (`TRAP_GRID` from `tests/test_lookahead_expectimax.py`); its values were computed with the project code by the main session, not stored in `results/`.
- Weight tuning is Phase 8 (improvement loop, not started) and is listed as future work. Older text that called tuning "Phase 7" was dropped, because Phase 7 became the replay viewer.
- The corner verdict ("harmful") is kept with all its caveats, as in the old report.

## Numbers without a source file in results/

- Worked example values (board evaluations, move values), from the main session's run of the project code.
- Estimates 192, 9,216, 442,368 and the factor 48 (derived, E = 6, constant-E assumption).
- Test counts (438 passed in the full suite at this commit; 445 at the end of Phase 7b, before the refactor commit; 300 boards at depth 2, 30 at depth 3, 500 and 12 TT boards) come from the Phase 4 and 7b notes and `pytest`, not from `results/`.
- The 12-15 bucket having 81 candidate boards comes from the Phase 4 script output.
- The 6,561 / 308,367 / 3,807 scale examples are arithmetic from the heuristic formula.

## Open questions

- Phase 8 (weight tuning with paired seeds) is not done; smoothness (30) and corner (2000) are still untuned guesses.
- The unexplained single-game time spikes were not investigated (`results/phase5_move_times.csv.gz` has the raw data).
- The demo GIF is missing; the README has only a comment at its place.
