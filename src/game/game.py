"""Stateful 2048 game with a seedable random number generator."""

from __future__ import annotations

import random
from dataclasses import dataclass

from . import board as _b
from .board import Direction


@dataclass(frozen=True)
class StepResult:
    """Outcome of one :meth:`Game.step` call."""

    moved: bool
    score_gain: int
    done: bool


class Game:
    """A 2048 game. All randomness comes from the game's own ``random.Random``."""

    def __init__(self, seed: int | None = None) -> None:
        """Create a game and spawn the two starting tiles."""
        self.rng = random.Random(seed)
        self._board = 0
        self._score = 0
        self._moves = 0
        self.reset()

    @classmethod
    def from_board(cls, board: int, seed: int | None = None, score: int = 0) -> Game:
        """Create a game from an existing bitboard (no tiles are spawned)."""
        game = cls(seed)
        game._board = board
        game._score = score
        game._moves = 0
        return game

    def reset(self) -> None:
        """Clear board, score and move count, then spawn two tiles."""
        self._board = 0
        self._score = 0
        self._moves = 0
        self._spawn()
        self._spawn()

    def _spawn(self) -> None:
        """Place a 2 (90%) or 4 (10%) on a uniformly random empty cell."""
        empty = _b.empty_cells(self._board)
        if not empty:
            return
        cell = self.rng.choice(empty)
        exponent = 1 if self.rng.random() < 0.9 else 2
        self._board |= exponent << (4 * cell)

    def step(self, direction: Direction) -> StepResult:
        """Play a move. Illegal moves change nothing and spawn nothing."""
        new, gain = _b.move(self._board, direction)
        if new == self._board:
            return StepResult(False, 0, self.done)
        self._board = new
        self._score += gain
        self._moves += 1
        self._spawn()
        return StepResult(True, gain, self.done)

    @property
    def board(self) -> int:
        """Current bitboard."""
        return self._board

    @property
    def score(self) -> int:
        """Accumulated score."""
        return self._score

    @property
    def moves(self) -> int:
        """Number of legal moves played."""
        return self._moves

    @property
    def max_tile(self) -> int:
        """Largest tile value on the board."""
        return _b.max_tile(self._board)

    @property
    def done(self) -> bool:
        """True when no legal move remains."""
        return _b.is_game_over(self._board)
