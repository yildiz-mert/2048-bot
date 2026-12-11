"""Play full games with a bot and record the results."""

from __future__ import annotations

import time
from dataclasses import dataclass

from src.game import Game

from .base import Bot


MILESTONE_TILES: tuple[int, ...] = (512, 1024, 2048)


@dataclass(frozen=True)
class GameRecord:
    """Summary of one finished (or truncated) game.

    ``move_times_ms`` holds every per-move ``choose_move`` time in milliseconds
    when the game was played with ``record_times=True``, else ``None``.
    ``boards`` holds the board (int) passed to ``choose_move`` before each move
    when played with ``record_boards=True`` (so ``len(boards) == moves``), else
    ``None``.
    ``first_move_to_tile`` is an immutable tuple of ``(tile, move)`` pairs, one
    per tile in ``MILESTONE_TILES`` (512, 1024, 2048). ``move`` is the 1-based
    number of moves made when the max tile first became >= ``tile``, or ``None``
    if never reached. Use ``dict(record.first_move_to_tile)`` for a mapping.
    """

    bot_name: str
    seed: int
    score: int
    max_tile: int
    moves: int
    total_time_s: float
    mean_move_time_ms: float
    max_move_time_ms: float
    move_times_ms: tuple[float, ...] | None = None
    first_move_to_tile: tuple[tuple[int, int | None], ...] = tuple(
        (tile, None) for tile in MILESTONE_TILES
    )
    boards: tuple[int, ...] | None = None


def play_game(
    bot: Bot,
    seed: int,
    max_moves: int | None = None,
    record_times: bool = False,
    record_boards: bool = False,
) -> GameRecord:
    """Play one game of ``bot`` on ``Game(seed)`` and return its record.

    Only ``bot.choose_move`` is timed. Stops when the game is over or after
    ``max_moves`` moves. With ``record_times`` the per-move times (ms) are stored
    in the record; with ``record_boards`` the board before each move is stored.
    The move at which each milestone tile was first reached is
    always tracked. Raises ``RuntimeError`` if the bot returns an illegal move.
    """
    game = Game(seed)
    times: list[float] = []
    boards: list[int] = []
    reached: dict[int, int | None] = {tile: None for tile in MILESTONE_TILES}
    pending = list(MILESTONE_TILES)  # milestones not reached yet, ascending
    while not game.done and (max_moves is None or len(times) < max_moves):
        if record_boards:
            boards.append(game.board)
        start = time.perf_counter()
        direction = bot.choose_move(game.board)
        times.append(time.perf_counter() - start)
        if not game.step(direction).moved:
            raise RuntimeError(
                f"bot {bot.name!r} returned illegal move {direction!r} "
                f"(seed={seed}, move={len(times)})"
            )
        if pending and game.max_tile >= pending[0]:
            while pending and game.max_tile >= pending[0]:
                reached[pending.pop(0)] = game.moves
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
        move_times_ms=tuple(t * 1000 for t in times) if record_times else None,
        first_move_to_tile=tuple(reached.items()),
        boards=tuple(boards) if record_boards else None,
    )
