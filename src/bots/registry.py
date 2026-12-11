"""Named bots for experiments and the report."""

from __future__ import annotations

from dataclasses import replace

from .base import Bot
from .corner_bot import CornerBot
from .heuristics import DEFAULT_WEIGHTS, Weights
from .lookahead_bot import LookaheadBot
from .random_bot import RandomBot

BOT_NAMES: tuple[str, ...] = (
    "random",
    "corner",
    "lookahead-1",
    "lookahead-2",
    "lookahead-3",
)

# Heuristic-weight variants for the ablation study (zero switches a term off).
ABLATION_VARIANTS: dict[str, Weights] = {
    "full": DEFAULT_WEIGHTS,
    "no-empty": replace(DEFAULT_WEIGHTS, empty=0),
    "no-mono": replace(DEFAULT_WEIGHTS, monotonicity=0),
    "no-smooth": replace(DEFAULT_WEIGHTS, smoothness=0),
    "no-corner": replace(DEFAULT_WEIGHTS, corner=0),
    "only-mono": replace(DEFAULT_WEIGHTS, empty=0, smoothness=0, corner=0),
    "only-mono-corner": replace(DEFAULT_WEIGHTS, empty=0, smoothness=0),
    "no-mono-corner": replace(DEFAULT_WEIGHTS, monotonicity=0, corner=0),
    "corner-20000": replace(DEFAULT_WEIGHTS, corner=20000),
    "corner-200000": replace(DEFAULT_WEIGHTS, corner=200000),
}

_ABLATION_PREFIX = "lookahead-"


def ablation_bot_name(depth: int, variant: str) -> str:
    """Return the bot name ``lookahead-{depth}:{variant}`` (not validated)."""
    return f"{_ABLATION_PREFIX}{depth}:{variant}"


def _make_ablation_bot(name: str) -> LookaheadBot:
    """Parse ``lookahead-{d}:{variant}`` and build the bot; ValueError if bad."""
    head, _, variant = name.partition(":")
    depth_text = head[len(_ABLATION_PREFIX):] if head.startswith(_ABLATION_PREFIX) else ""
    if not depth_text.isascii() or not depth_text.isdigit() or int(depth_text) < 1:
        raise ValueError(
            f"malformed bot name {name!r}; expected 'lookahead-<depth>:<variant>' "
            "with an integer depth >= 1"
        )
    if variant not in ABLATION_VARIANTS:
        raise ValueError(
            f"unknown ablation variant {variant!r} in {name!r}; valid variants: "
            f"{', '.join(ABLATION_VARIANTS)}"
        )
    return LookaheadBot(int(depth_text), ABLATION_VARIANTS[variant], name=name)


def make_bot(name: str, seed: int | None = None) -> Bot:
    """Create the bot called ``name``.

    ``seed`` only affects ``random`` (``None`` means seed 0, so runs are
    reproducible by default); deterministic bots ignore it. Names of the form
    ``lookahead-{depth}:{variant}`` (see ``ABLATION_VARIANTS``) build a lookahead
    bot with that variant's weights.
    """
    if name == "random":
        return RandomBot(0 if seed is None else seed)
    if name == "corner":
        return CornerBot()
    if name == "lookahead-1":
        return LookaheadBot(1)
    if name == "lookahead-2":
        return LookaheadBot(2)
    if name == "lookahead-3":
        return LookaheadBot(3)
    if ":" in name:
        return _make_ablation_bot(name)
    raise ValueError(f"unknown bot {name!r}; valid names: {', '.join(BOT_NAMES)}")
