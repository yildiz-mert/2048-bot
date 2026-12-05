"""Board evaluation heuristics for the lookahead bots.

All terms work on tile exponents ``r`` (0 = empty, 1 = tile 2, 2 = tile 4, ...).
The row-based terms are precomputed over all 65,536 rows at import time, like
the move tables in :mod:`src.game.board`. Columns reuse the same tables on the
rows of the transposed board.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.game import transpose

_ROW_MASK = 0xFFFF


@dataclass(frozen=True)
class Weights:
    """One weight per heuristic term; a weight of 0 switches its term off."""

    empty: float
    monotonicity: float
    smoothness: float
    corner: float


# empty and monotonicity come from nneonneo/2048-ai; smoothness and corner are
# unsourced starting guesses to be tuned later.
DEFAULT_WEIGHTS = Weights(
    empty=270.0, monotonicity=47.0, smoothness=30.0, corner=2000.0
)


def _build_tables() -> tuple[list[int], list[int], list[int], list[int]]:
    """Build per-row tables: empty count, monotonicity, smoothness, max exponent."""
    empty = [0] * 65536
    mono = [0] * 65536
    smooth = [0] * 65536
    top = [0] * 65536
    for row in range(65536):
        cells = [(row >> (4 * i)) & 0xF for i in range(4)]
        empty[row] = cells.count(0)
        top[row] = max(cells)
        left = right = 0
        for i in range(1, 4):
            a = cells[i - 1] ** 4
            b = cells[i] ** 4
            left += max(0, a - b)
            right += max(0, b - a)
        mono[row] = min(left, right)
        filled = [c for c in cells if c]
        smooth[row] = sum(abs(a - b) for a, b in zip(filled, filled[1:]))
    return empty, mono, smooth, top


_EMPTY, _MONO, _SMOOTH, _TOP = _build_tables()

# Nibble positions of the four corner cells within the 64-bit board.
_CORNER_SHIFTS = (0, 12, 48, 60)


def empty_term(board: int) -> int:
    """Return the number of empty cells (each cell counted once)."""
    t = _EMPTY
    return (
        t[board & 0xFFFF]
        + t[(board >> 16) & 0xFFFF]
        + t[(board >> 32) & 0xFFFF]
        + t[board >> 48]
    )


def monotonicity_term(board: int) -> int:
    """Return the monotonicity penalty summed over rows and columns (>= 0)."""
    t = _MONO
    c = transpose(board)
    return (
        t[board & 0xFFFF]
        + t[(board >> 16) & 0xFFFF]
        + t[(board >> 32) & 0xFFFF]
        + t[board >> 48]
        + t[c & 0xFFFF]
        + t[(c >> 16) & 0xFFFF]
        + t[(c >> 32) & 0xFFFF]
        + t[c >> 48]
    )


def smoothness_term(board: int) -> int:
    """Return the smoothness penalty summed over rows and columns (>= 0)."""
    t = _SMOOTH
    c = transpose(board)
    return (
        t[board & 0xFFFF]
        + t[(board >> 16) & 0xFFFF]
        + t[(board >> 32) & 0xFFFF]
        + t[board >> 48]
        + t[c & 0xFFFF]
        + t[(c >> 16) & 0xFFFF]
        + t[(c >> 32) & 0xFFFF]
        + t[c >> 48]
    )


def corner_term(board: int) -> int:
    """Return 1 if a max-exponent tile sits in any corner, else 0."""
    t = _TOP
    best = max(
        t[board & 0xFFFF],
        t[(board >> 16) & 0xFFFF],
        t[(board >> 32) & 0xFFFF],
        t[board >> 48],
    )
    if best == 0:
        return 0
    for shift in _CORNER_SHIFTS:
        if (board >> shift) & 0xF == best:
            return 1
    return 0


def evaluate(board: int, weights: Weights = DEFAULT_WEIGHTS) -> float:
    """Return the weighted heuristic value of ``board`` (higher is better).

    ``empty * empty_cells - monotonicity * mono - smoothness * smooth
    + corner * corner``. Terms with weight 0 are skipped entirely.
    """
    total = 0.0
    if weights.empty:
        total += weights.empty * empty_term(board)
    if weights.monotonicity:
        total -= weights.monotonicity * monotonicity_term(board)
    if weights.smoothness:
        total -= weights.smoothness * smoothness_term(board)
    if weights.corner:
        total += weights.corner * corner_term(board)
    return total
