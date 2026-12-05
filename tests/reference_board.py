"""Independent, simple, list-based reference 2048 engine.

This module deliberately does NOT import anything from ``src``. It is used to
cross-check the bitboard engine in tests and to benchmark it.

Representation: a grid is a 4x4 list of lists of tile values (0 = empty,
otherwise 2, 4, 8, ...). ``grid[r][c]`` is row ``r``, column ``c``.

Directions use the same numbering as ``src.game.Direction``:
``UP = 0, DOWN = 1, LEFT = 2, RIGHT = 3``. UP moves toward row 0, LEFT toward
column 0. Direction arguments may be an int (or IntEnum) or a name such as
``"up"`` / ``"LEFT"``.

Rules: tiles slide as far as possible; starting from the side moved toward,
two adjacent equal tiles merge into one; each tile merges at most once per
move; the score gain is the sum of the values of the created tiles. Two tiles
of value ``MAX_TILE`` (32768) do not merge, mirroring the documented limit of
the bitboard engine.

Public API:
    ref_move(grid, direction) -> (new_grid, score_gain)
    ref_legal_moves(grid) -> list[int]
    ref_is_game_over(grid) -> bool
    ref_spawn(grid, rng) -> new_grid
    DIRECTIONS, UP, DOWN, LEFT, RIGHT, MAX_TILE
"""

from __future__ import annotations

import random

UP, DOWN, LEFT, RIGHT = 0, 1, 2, 3
DIRECTIONS = (UP, DOWN, LEFT, RIGHT)
MAX_TILE = 32768

_NAMES = {"up": UP, "down": DOWN, "left": LEFT, "right": RIGHT}

Grid = list[list[int]]


def _dir_index(direction) -> int:
    """Normalise a direction given as a name or int to 0..3."""
    if isinstance(direction, str):
        return _NAMES[direction.lower()]
    d = int(direction)
    if d not in DIRECTIONS:
        raise ValueError(f"invalid direction: {direction!r}")
    return d


def _slide_merge(line: list[int]) -> tuple[list[int], int]:
    """Slide and merge a line toward index 0. Returns (new_line, score)."""
    tiles = [v for v in line if v != 0]
    out: list[int] = []
    score = 0
    i = 0
    while i < len(tiles):
        if i + 1 < len(tiles) and tiles[i] == tiles[i + 1] and tiles[i] < MAX_TILE:
            merged = tiles[i] * 2
            out.append(merged)
            score += merged
            i += 2
        else:
            out.append(tiles[i])
            i += 1
    out += [0] * (len(line) - len(out))
    return out, score


def ref_move(grid: Grid, direction) -> tuple[Grid, int]:
    """Apply a move to a copy of ``grid``; return ``(new_grid, score_gain)``.

    An unchanged returned grid means the move was illegal. No tile spawns.
    """
    d = _dir_index(direction)
    new = [[0] * 4 for _ in range(4)]
    total = 0
    for k in range(4):
        # Extract line k ordered so that index 0 is the side moved toward.
        if d == LEFT:
            line = [grid[k][c] for c in range(4)]
        elif d == RIGHT:
            line = [grid[k][c] for c in range(3, -1, -1)]
        elif d == UP:
            line = [grid[r][k] for r in range(4)]
        else:  # DOWN
            line = [grid[r][k] for r in range(3, -1, -1)]
        res, score = _slide_merge(line)
        total += score
        for i, v in enumerate(res):
            if d == LEFT:
                new[k][i] = v
            elif d == RIGHT:
                new[k][3 - i] = v
            elif d == UP:
                new[i][k] = v
            else:
                new[3 - i][k] = v
    return new, total


def ref_legal_moves(grid: Grid) -> list[int]:
    """Return the directions (ints 0..3, ascending) that change the grid."""
    return [d for d in DIRECTIONS if ref_move(grid, d)[0] != grid]


def ref_is_game_over(grid: Grid) -> bool:
    """True if no move changes the grid."""
    return not ref_legal_moves(grid)


def ref_spawn(grid: Grid, rng: random.Random) -> Grid:
    """Return a copy of ``grid`` with a new tile on a uniform empty cell.

    The tile is 2 with probability 0.9, else 4. If there is no empty cell the
    grid is returned unchanged (as a copy). Uses ``rng.choice`` over the empty
    cells in row-major order, then ``rng.random()``.
    """
    new = [row[:] for row in grid]
    empty = [(r, c) for r in range(4) for c in range(4) if new[r][c] == 0]
    if not empty:
        return new
    r, c = rng.choice(empty)
    new[r][c] = 2 if rng.random() < 0.9 else 4
    return new
