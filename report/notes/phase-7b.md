# Phase 7b lab note: live play server and live viewer

## What we built

- `src/viz/live.py`: a standard-library HTTP server. Start it with `python -m src.viz.live [--port 8048] [--host 127.0.0.1] [--no-browser]`. All session state sits in a `LiveState` object behind one lock, so it can be used and tested without HTTP.
- Endpoints:
  - `GET /` serves `viewer/replay.html`; `GET /api/bots` lists the bots and the default pairing.
  - `POST /api/games` starts a session with 1 or 2 bots and a seed (or a random one). `POST /api/games/<id>/step` advances it by `n` moves (1 to 50). `GET /api/games/<id>/replay` returns the game so far.
  - `POST /api/human` starts a human game with an advisor bot. `POST /api/human/<id>/move` plays a move. `GET /api/human/<id>/hint` returns the advisor's move. `GET /api/human/<id>/replay` returns the game so far.
- Client-driven pacing: every request advances a game by a bounded number of moves, so no background threads are needed. Each `step` reply also carries the current board, score and max tile per game.
- Two-bot race: both bots play the same seed on a shared move counter. A finished game stays on its last board while the other continues.
- Human mode: arrow keys or WASD. Illegal moves change nothing, shake the board and do not consult the advisor. The advisor is a separate bot instance, so hints never change the game. After each move the server reports which move the advisor would have played and a running agreement rate (agreed moves out of all moves).
- "Download JSON" exports the live or human game in replay schema v1. Each game carries an extra `complete` flag (false while unfinished). Human games use the bot name `human`.
- `src/viz/replay.py`: the `record_game` loop moved into a `GameStepper` class, with `apply_move` as the shared single-move helper. `record_game` uses it.
- `viewer/replay.html`: a live panel (1 or 2 bots, seed or random), cumulative think time per bot, a "thinking..." hint when a request takes longer than 150 ms, and a human tab. It still works under `file://` as a plain replay viewer.
- Not touched: `src/game`, `src/bots`. No new dependencies.

## Design choices and why

- **One viewer file, not a separate `live.html`.** Two files would duplicate the rendering and animation code. The live panel is only shown when the page is served by the live server.
- **`GameStepper` for both modes.** Live games and recorded games run the same code (`Game(seed)`, then `make_bot(name, seed)`, same order as `play_game`), so they are identical by construction.
- **No real-time race.** Two CPU-bound Python bots in threads would slow each other down and distort the timing. A shared move counter, advanced on request, keeps each bot's `ms` meaningful as its own think time.
- **No per-direction values in the advisor.** Showing a value for each direction would require changes to the search code. The advisor only returns a direction.
- **Hint cache per board.** Asking for a hint and then moving calls the advisor once. For deterministic bots this equals calling it again; for `random` the advisor RNG advances once per distinct board.
- **Limits.** At most 8 sessions, request bodies up to 64 KiB, seeds in 0 to 2^32 - 1. The default bind is `127.0.0.1`.

## Verification

Sources: `tests/test_live.py` and the test run. No experiments were run in this phase and nothing new was written to `results/`.

- 87 new tests in `tests/test_live.py`. The full suite had 445 passed in about 56 s.
- Live games equal `record_game` output, and equal the rows of `results/phase5_games.csv`, for seeds 0 to 2.
- The Phase 7 replay tests still pass with `record_game` rebuilt on `GameStepper`.

## Surprises

None to report from the tests. The one structural finding was that moving the loop into `GameStepper` needed no change to the recorded output.

## Limitations and open questions

- The browser page has no automated tests and had not yet been checked by hand in a browser at commit time (only `node --check` on its script); the user checks it by hand.
- The `ms` values shown live are informational, not benchmarks. They include the load of a machine that may be busy, and the server handles requests in threads. Timing results stay with `results/phase4_*` and `results/phase6_timing.csv`.
- When more than 8 sessions exist, the oldest by creation order is evicted, even if it is still in use. A long-idle tab can therefore get a 404 on its next request.
- Open: the server has no authentication. It is meant for local use on the default host.
