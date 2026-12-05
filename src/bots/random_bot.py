"""A bot that plays a uniformly random legal move."""

from __future__ import annotations

import random

from src.game import Direction, legal_moves


class RandomBot:
    """Picks uniformly among the legal moves using its own seeded RNG."""

    name = "random"

    def __init__(self, seed: int | None = None) -> None:
        """Create the bot with its own ``random.Random(seed)``."""
        self.rng = random.Random(seed)

    def choose_move(self, board: int) -> Direction:
        """Return a uniformly random legal move."""
        return self.rng.choice(legal_moves(board))
