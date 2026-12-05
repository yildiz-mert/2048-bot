"""Named bots for experiments and the report."""

from __future__ import annotations

from .base import Bot
from .corner_bot import CornerBot
from .lookahead_bot import LookaheadBot
from .random_bot import RandomBot

BOT_NAMES: tuple[str, ...] = ("random", "corner", "lookahead-1")


def make_bot(name: str, seed: int | None = None) -> Bot:
    """Create the bot called ``name``.

    ``seed`` only affects ``random`` (``None`` means seed 0, so runs are
    reproducible by default); deterministic bots ignore it.
    """
    if name == "random":
        return RandomBot(0 if seed is None else seed)
    if name == "corner":
        return CornerBot()
    if name == "lookahead-1":
        return LookaheadBot(1)
    raise ValueError(f"unknown bot {name!r}; valid names: {', '.join(BOT_NAMES)}")
