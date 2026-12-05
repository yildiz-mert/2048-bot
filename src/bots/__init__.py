"""Bots and the game runner."""

from .base import Bot
from .corner_bot import CornerBot
from .heuristics import (
    DEFAULT_WEIGHTS,
    Weights,
    corner_term,
    empty_term,
    evaluate,
    monotonicity_term,
    smoothness_term,
)
from .lookahead_bot import LookaheadBot
from .random_bot import RandomBot
from .registry import BOT_NAMES, make_bot
from .runner import GameRecord, play_game

__all__ = [
    "Bot", "RandomBot", "CornerBot", "LookaheadBot", "GameRecord", "play_game",
    "Weights", "DEFAULT_WEIGHTS", "evaluate", "empty_term",
    "monotonicity_term", "smoothness_term", "corner_term",
    "BOT_NAMES", "make_bot",
]
