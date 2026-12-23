"""Independent, slow reference expectimax for cross-checking LookaheadBot.

Built only on the grid-based ``reference_board`` moves. Nothing from the bot's
search is reused; only ``evaluate`` and ``from_grid`` (the leaf function) come
from ``src``.

Definition (see "The math behind the lookahead" in report/report.md): root = own move over legal directions; after an own
move with 0 moves left, the leaf is ``evaluate`` of the moved board (no
spawn); otherwise a chance node follows (uniform empty cell, 2 with p = 0.9,
4 with p = 0.1) and then a max node over the moves that change the grid. A max
node without a legal move is worth ``GAME_OVER = -1e9``.
"""

from __future__ import annotations

from src.bots.heuristics import DEFAULT_WEIGHTS, evaluate
from src.game import from_grid

from .reference_board import DIRECTIONS, ref_move

GAME_OVER = -1e9


def _after_move(grid, moves_left, weights):
    if moves_left == 0:
        return evaluate(from_grid(grid), weights)
    empty = [(r, c) for r in range(4) for c in range(4) if grid[r][c] == 0]
    total = 0.0
    for r, c in empty:
        for tile, p in ((2, 0.9), (4, 0.1)):
            g = [row[:] for row in grid]
            g[r][c] = tile
            total += p * _max_node(g, moves_left, weights)
    return total / len(empty)


def _max_node(grid, moves_left, weights):
    best = None
    for d in DIRECTIONS:
        new, _ = ref_move(grid, d)
        if new == grid:
            continue
        v = _after_move(new, moves_left - 1, weights)
        if best is None or v > best:
            best = v
    return GAME_OVER if best is None else best


def ref_root_values(grid, depth, weights=DEFAULT_WEIGHTS):
    """Return ``{direction_int: value}`` for every legal root move."""
    out = {}
    for d in DIRECTIONS:
        new, _ = ref_move(grid, d)
        if new != grid:
            out[d] = _after_move(new, depth - 1, weights)
    return out
