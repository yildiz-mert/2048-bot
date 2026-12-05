# Phase 1 Lab Note: Game Engine

## What we built

A 2048 engine in `src/game/board.py` (stateless board functions) and `src/game/game.py` (stateful `Game`).

Rules implemented:
- 4x4 board. A move slides all tiles toward the chosen side and merges equal neighbours.
- Each tile merges at most once per move. Merging starts from the side moved toward (`[2,2,2,0]` moved left gives `[4,2,0,0]`).
- After a legal move one tile spawns on a uniformly random empty cell: 2 with probability 90%, 4 with probability 10%.
- Score is the sum of the values of the tiles created by merges.
- An illegal move (one that changes nothing) does not spawn a tile and is not counted as a move.
- The game is over when no direction changes the board.
- Every `Game` owns its own `random.Random(seed)`, so a seed fully determines a game.

Verification (tests in `tests/`): merge cases in all four directions, a cross-check of the bitboard engine against the independent list-based engine `tests/reference_board.py` on random boards, spawn ratio and spawn position, seed determinism, illegal moves, game-over detection and grid round-trips.

## Algorithm and why

The board is one 64-bit integer: 16 cells, 4 bits each, each nibble holding the tile exponent (0 = empty, 1 = 2, 2 = 4, ...). Left and right moves use lookup tables (result row and score gain) precomputed over all 65,536 possible 16-bit rows. Up and down transpose the board, apply the row tables, and transpose back.

Why: the later expectimax bot must generate moves very fast in pure Python to fit the 100 ms per-move budget. Integer boards are also hashable, which suits a transposition table later. The list-based reference engine is the correctness oracle and the speed baseline.

## Results

Source: `results/engine_benchmark.csv`. Medians over the 5 repeats per engine and operation. Seed 20240601, Python 3.12.7, platform `macOS-10.16-x86_64-i386-64bit` (the `seed`, `python_version` and `platform` columns). A `move` call is one direction on one board (8,000 calls per repeat); `legal_moves` and `is_game_over` are one call per board (2,000 calls per repeat).

| Operation | Bitboard (us/call) | Bitboard (calls/s) | List reference (us/call) | List reference (calls/s) | Speedup |
|---|---|---|---|---|---|
| move | 1.16 | 858,757 | 4.81 | 207,687 | 4.13x |
| legal_moves | 5.34 | 187,426 | 19.53 | 51,192 | 3.66x |
| is_game_over | 5.33 | 187,508 | 19.68 | 50,814 | 3.69x |

Calls/s is the value from the median-time repeat; speedup is reference median over bitboard median.

## Surprises

- The speedup is about 4x on `move` (and 3.7x on the other two operations), well below the commander's planning estimate of 10-50x.
- `legal_moves` and `is_game_over` cost about 4.6 `move` calls each (5.34 us vs 1.16 us, same CSV), because they try all four directions.
- Design limit: the largest tile is 32768, and two 32768 tiles do not merge (documented in `board.py` and tested).

## Open questions

- Is about 4x enough for depth-3 expectimax under 100 ms per move? To be measured in Phase 4.
- Could a per-row "changes" table make the legality check much cheaper than trying four moves?
- Should the one-time row-table build at import matter? It was not saved to `results/`, so it is not quantified here.
