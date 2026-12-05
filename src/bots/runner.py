"""Play full games with a bot and record the results."""

from __future__ import annotations

import time
from dataclasses import dataclass

from src.game import Game

from .base import Bot


@dataclass(frozen=True)
class GameRecord:
    """Summary of one finished (or truncated) game."""

    bot_name: str
    seed: int
    score: int
    max_tile: int
    moves: int
    total_time_s: float
    mean_move_time_ms: float
    max_move_time_ms: float


def play_game(bot: Bot, seed: int, max_moves: int | None = None) -> GameRecord:
    """Play one game of ``bot`` on ``Game(seed)`` and return its record.

    Only ``bot.choose_move`` is timed. Stops when the game is over or after
    ``max_moves`` moves. Raises ``RuntimeError`` if the bot returns an illegal move.
    """
    game = Game(seed)
    times: list[float] = []
    while not game.done and (max_moves is None or len(times) < max_moves):
        start = time.perf_counter()
        direction = bot.choose_move(game.board)
        times.append(time.perf_counter() - start)
        if not game.step(direction).moved:
            raise RuntimeError(
                f"bot {bot.name!r} returned illegal move {direction!r} "
                f"(seed={seed}, move={len(times)})"
            )
    total = sum(times)
    n = len(times)
    return GameRecord(
        bot_name=bot.name,
        seed=seed,
        score=game.score,
        max_tile=game.max_tile,
        moves=game.moves,
        total_time_s=total,
        mean_move_time_ms=total / n * 1000 if n else 0.0,
        max_move_time_ms=max(times) * 1000 if n else 0.0,
    )
