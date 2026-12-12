"""Record full bot games as JSON replays for ``viewer/replay.html``.

Cell numbering matches ``src.game.board``: ``cell = 4 * r + c``, row 0 is the
UP side and column 0 is the LEFT side. Board values are tile exponents
(0 empty, 1 = 2, 2 = 4, ...).

CLI::

    python -m src.viz.replay --bots lookahead-2 lookahead-3 --seed 7 \\
        --out results/replays/seed7.json
"""

from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import time
from pathlib import Path

from src.bots.registry import make_bot
from src.game import Direction, Game, move
from src.game.board import MAX_EXPONENT

SCHEMA_VERSION = 1

Movement = tuple[int, int, bool]


def board_to_cells(board: int) -> list[int]:
    """Unpack a bitboard into 16 exponents in cell order ``4 * r + c``."""
    return [(board >> (4 * i)) & 0xF for i in range(16)]


def _lines(direction: Direction) -> list[list[int]]:
    """Return the four lines of cells, each ordered from the side moved toward."""
    if direction == Direction.LEFT:
        return [[4 * r + c for c in range(4)] for r in range(4)]
    if direction == Direction.RIGHT:
        return [[4 * r + c for c in range(3, -1, -1)] for r in range(4)]
    if direction == Direction.UP:
        return [[4 * r + c for r in range(4)] for c in range(4)]
    return [[4 * r + c for r in range(3, -1, -1)] for c in range(4)]


def tile_movements(board: int, direction: Direction) -> list[Movement]:
    """Return ``(from_cell, to_cell, merged)`` for every tile on ``board``.

    Tiles that stay put appear with ``from == to``. A merge yields two entries
    (both ``merged=True``) with the same ``to_cell``. Consistent with
    :func:`src.game.board.move`: merging starts at the side moved toward, each
    tile merges at most once, and two max-exponent tiles do not merge.
    """
    cells = board_to_cells(board)
    result: list[Movement] = []
    for line in _lines(direction):
        tiles = [(cell, cells[cell]) for cell in line if cells[cell]]
        slot = 0
        i = 0
        while i < len(tiles):
            cell, exp = tiles[i]
            if (
                i + 1 < len(tiles)
                and tiles[i + 1][1] == exp
                and exp < MAX_EXPONENT
            ):
                result.append((cell, line[slot], True))
                result.append((tiles[i + 1][0], line[slot], True))
                i += 2
            else:
                result.append((cell, line[slot], False))
                i += 1
            slot += 1
    return result


def apply_move(game: Game, direction: Direction, ms: float) -> dict | None:
    """Play ``direction`` on ``game`` and return the move entry for the replay.

    Returns ``None`` (and leaves the game untouched) when the move is illegal.
    Raises ``RuntimeError`` if the spawn did not fill exactly one empty cell.
    """
    before = game.board
    post, _ = move(before, direction)
    result = game.step(direction)
    if not result.moved:
        return None
    pre_cells = board_to_cells(post)
    after_cells = board_to_cells(game.board)
    diff = [i for i in range(16) if pre_cells[i] != after_cells[i]]
    if len(diff) != 1 or pre_cells[diff[0]] != 0:
        raise RuntimeError(f"spawn did not change exactly one empty cell: {diff}")
    cell = diff[0]
    return {
        "board": board_to_cells(before),
        "dir": direction.name,
        "tiles": [list(m) for m in tile_movements(before, direction)],
        "spawn": [cell, 1 << after_cells[cell]],
        "gain": result.score_gain,
        "score": game.score,
        "ms": round(ms, 3),
    }


def build_game_dict(
    bot: str, seed: int, initial_board: list, game: Game, moves: list
) -> dict:
    """Build the replay dict of one game; ``moves`` is copied to a new list."""
    return {
        "bot": bot,
        "seed": seed,
        "initial_board": initial_board,
        "final_board": board_to_cells(game.board),
        "final_score": game.score,
        "max_tile": game.max_tile,
        "moves": list(moves),
    }


class GameStepper:
    """Plays one bot game move by move, producing replay entries.

    Uses ``Game(seed)`` and ``make_bot(bot_name, seed)`` in the same order as
    ``src.bots.runner.play_game``; only ``choose_move`` is timed.
    """

    def __init__(self, bot_name: str, seed: int) -> None:
        """Create the game and the bot and remember the initial board."""
        self.bot_name = bot_name
        self.seed = seed
        self.game = Game(seed)
        self.bot = make_bot(bot_name, seed)
        self.initial_board: list[int] = board_to_cells(self.game.board)
        self.entries: list[dict] = []

    @property
    def done(self) -> bool:
        """True when the game has no legal move left."""
        return self.game.done

    def step(self) -> dict | None:
        """Play the bot's next move and return its entry, or None if done."""
        if self.game.done:
            return None
        before = self.game.board
        start = time.perf_counter()
        direction = self.bot.choose_move(before)
        ms = (time.perf_counter() - start) * 1000
        entry = apply_move(self.game, direction, ms)
        if entry is None:
            raise RuntimeError(
                f"bot {self.bot_name!r} returned illegal move {direction!r} "
                f"(seed={self.seed}, move={len(self.entries) + 1})"
            )
        self.entries.append(entry)
        return entry

    def to_game_dict(self) -> dict:
        """Return the replay dict of the game as played so far."""
        return build_game_dict(
            self.bot_name, self.seed, self.initial_board, self.game, self.entries
        )


def record_game(bot_name: str, seed: int) -> dict:
    """Play one game to the end and return its replay dict."""
    stepper = GameStepper(bot_name, seed)
    while stepper.step() is not None:
        pass
    return stepper.to_game_dict()


def _git_commit() -> str | None:
    """Return the short git hash of HEAD, or None if unavailable."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=True, timeout=10,
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def make_replay(games: list[dict], seed: int) -> dict:
    """Wrap game dicts in the schema-v1 replay envelope."""
    return {
        "schema_version": SCHEMA_VERSION,
        "seed": seed,
        "created": datetime.date.today().isoformat(),
        "git_commit": _git_commit(),
        "games": games,
    }


def record_replay(bot_names: list[str], seed: int) -> dict:
    """Record one game per bot on the same seed into a single replay dict.

    Output is deterministic apart from each move's ``ms`` and the top-level
    ``created`` and ``git_commit`` fields.
    """
    return make_replay([record_game(name, seed) for name in bot_names], seed)


def main(argv: list[str] | None = None) -> None:
    """Command-line entry point: record a replay and write it as JSON."""
    parser = argparse.ArgumentParser(description="Record a 2048 bot replay.")
    parser.add_argument("--bots", nargs="+", required=True, help="bot names")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", required=True, help="output JSON path")
    args = parser.parse_args(argv)
    replay = record_replay(args.bots, args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(replay, separators=(",", ":")), encoding="utf-8")
    for g in replay["games"]:
        print(
            f"{g['bot']} seed={g['seed']} score={g['final_score']} "
            f"max_tile={g['max_tile']} moves={len(g['moves'])}"
        )
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
