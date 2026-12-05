"""A deterministic bot that keeps the largest tile in the bottom-left corner."""

from __future__ import annotations

from src.game import Direction, legal_moves

# Move preference order: DOWN and LEFT are favoured, UP is a last resort.
CORNER_PRIORITY: tuple[Direction, ...] = (
    Direction.DOWN,
    Direction.LEFT,
    Direction.RIGHT,
    Direction.UP,
)


class CornerBot:
    """Returns the first legal move in :data:`CORNER_PRIORITY` order."""

    name = "corner"

    def choose_move(self, board: int) -> Direction:
        """Return the highest-priority legal move."""
        legal = set(legal_moves(board))
        for direction in CORNER_PRIORITY:
            if direction in legal:
                return direction
        raise ValueError("no legal move: board is game over")
