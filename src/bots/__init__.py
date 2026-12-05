"""Bots and the game runner."""

from .base import Bot
from .corner_bot import CornerBot
from .random_bot import RandomBot
from .runner import GameRecord, play_game

__all__ = ["Bot", "RandomBot", "CornerBot", "GameRecord", "play_game"]
