"""The :class:`Bot` protocol that every 2048 player implements."""

from __future__ import annotations

from typing import Protocol

from src.game import Direction


class Bot(Protocol):
    """A 2048 player.

    Contract:
      * ``choose_move`` is only called on boards that are not game over.
      * It must return a legal move for the given board.
      * Any randomness must come from the bot's own seeded ``random.Random``.
    """

    name: str

    def choose_move(self, board: int) -> Direction:
        """Return a legal move for ``board`` (a packed 64-bit bitboard)."""
        ...
