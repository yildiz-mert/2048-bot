"""Tests for src/bots/registry.py."""

import pytest

from src.bots import (
    BOT_NAMES,
    CornerBot,
    LookaheadBot,
    RandomBot,
    make_bot,
)
from src.bots.heuristics import DEFAULT_WEIGHTS

from .helpers import play_checked


def test_bot_names_contents():
    assert BOT_NAMES == ("random", "corner", "lookahead-1", "lookahead-2", "lookahead-3")


EXPECTED = {"random": RandomBot, "corner": CornerBot, "lookahead-1": LookaheadBot}


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_make_bot_class_and_name(name):
    bot = make_bot(name)
    assert type(bot) is EXPECTED[name]
    assert bot.name == name
    assert callable(bot.choose_move) and isinstance(bot.name, str)


@pytest.mark.parametrize("name", BOT_NAMES)
def test_every_registered_name_builds_matching_bot(name):
    assert make_bot(name, seed=1).name == name


def test_lookahead_depth_matches_name():
    assert make_bot("lookahead-1").depth == 1


def _moves(bot, game_seed, n=60):
    return play_checked(bot, game_seed, max_moves=n)[1]


def test_random_bot_reproducible_with_seed():
    assert _moves(make_bot("random", seed=42), 1) == _moves(make_bot("random", seed=42), 1)


def test_random_bot_default_seed_is_reproducible():
    assert _moves(make_bot("random"), 1) == _moves(make_bot("random", seed=None), 1)


def test_random_bot_different_seeds_differ():
    assert _moves(make_bot("random", seed=1), 1) != _moves(make_bot("random", seed=2), 1)


@pytest.mark.parametrize("name", ["corner", "lookahead-1"])
def test_deterministic_bots_ignore_seed(name):
    assert _moves(make_bot(name, seed=1), 5) == _moves(make_bot(name, seed=99), 5)


@pytest.mark.parametrize(
    "name",
    ["lookahead-4", "lookahead-0", "lookahead-01", "lookahead-x", "lookahead", "", "Random", "nope"],
)
def test_unknown_name_raises_value_error(name):
    with pytest.raises(ValueError):
        make_bot(name)


@pytest.mark.parametrize("depth", [1, 2, 3])
def test_make_bot_lookahead_depths(depth):
    bot = make_bot(f"lookahead-{depth}")
    assert type(bot) is LookaheadBot
    assert bot.depth == depth and bot.name == f"lookahead-{depth}"
    assert bot.weights == DEFAULT_WEIGHTS
