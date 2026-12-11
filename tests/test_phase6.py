"""Phase 6 tests: ablation variants, variant bot names, record_boards."""

import dataclasses

import pytest

from src.bots import BOT_NAMES, LookaheadBot, make_bot, play_game
from src.bots.heuristics import DEFAULT_WEIGHTS, Weights
from src.bots.registry import ABLATION_VARIANTS, ablation_bot_name
from src.game import Game, legal_moves, move

D = DEFAULT_WEIGHTS
EXPECTED_WEIGHTS = {
    "full": Weights(270.0, 47.0, 30.0, 2000.0),
    "no-empty": Weights(0, 47.0, 30.0, 2000.0),
    "no-mono": Weights(270.0, 0, 30.0, 2000.0),
    "no-smooth": Weights(270.0, 47.0, 0, 2000.0),
    "no-corner": Weights(270.0, 47.0, 30.0, 0),
    "only-mono": Weights(0, 47.0, 0, 0),
    "only-mono-corner": Weights(0, 47.0, 0, 2000.0),
    "no-mono-corner": Weights(270.0, 0, 30.0, 0),
    "corner-20000": Weights(270.0, 47.0, 30.0, 20000),
    "corner-200000": Weights(270.0, 47.0, 30.0, 200000),
}


def test_variant_keys():
    assert set(ABLATION_VARIANTS) == set(EXPECTED_WEIGHTS)
    assert len(ABLATION_VARIANTS) == 10


@pytest.mark.parametrize("variant", sorted(EXPECTED_WEIGHTS))
@pytest.mark.parametrize("depth", [1, 2, 3])
def test_variant_weights_and_name(variant, depth):
    exp = EXPECTED_WEIGHTS[variant]
    w = ABLATION_VARIANTS[variant]
    assert (w.empty, w.monotonicity, w.smoothness, w.corner) == (
        exp.empty, exp.monotonicity, exp.smoothness, exp.corner)
    name = ablation_bot_name(depth, variant)
    assert name == f"lookahead-{depth}:{variant}"
    bot = make_bot(name)
    assert isinstance(bot, LookaheadBot)
    assert bot.name == name
    assert bot.depth == depth
    assert bot.weights == exp


@pytest.mark.parametrize("name", [
    "lookahead-0:full", "lookahead-x:full", "lookahead-2:", "lookahead-2:nope",
    "foo:bar", "lookahead-:full", "lookahead--1:full", ":full",
])
def test_malformed_names_raise(name):
    with pytest.raises(ValueError):
        make_bot(name)


def test_unknown_plain_name_still_raises():
    with pytest.raises(ValueError):
        make_bot("lookahead-9")


def test_bot_names_unchanged():
    assert BOT_NAMES == ("random", "corner", "lookahead-1", "lookahead-2", "lookahead-3")
    for n in BOT_NAMES:
        assert make_bot(n, seed=1).name == n
    for d in (1, 2, 3):
        b = make_bot(f"lookahead-{d}")
        assert b.depth == d and b.weights == DEFAULT_WEIGHTS


def test_lookahead_default_name_and_custom_name():
    assert LookaheadBot(2).name == "lookahead-2"
    assert LookaheadBot(2, name="x").name == "x"


def same_play(a, b):
    assert (a.score, a.moves, a.max_tile) == (b.score, b.moves, b.max_tile)
    assert a.boards == b.boards


@pytest.mark.slow
@pytest.mark.parametrize("depth,seeds", [(1, [0, 1, 2]), (2, [0, 1])])
def test_full_variant_equals_plain_full_games(depth, seeds):
    for s in seeds:
        a = play_game(make_bot(f"lookahead-{depth}"), s, record_boards=True)
        b = play_game(make_bot(f"lookahead-{depth}:full"), s, record_boards=True)
        same_play(a, b)


@pytest.mark.slow
def test_full_variant_equals_plain_capped_depth3():
    for s in (0, 1):
        a = play_game(make_bot("lookahead-3"), s, max_moves=60, record_boards=True)
        b = play_game(make_bot("lookahead-3:full"), s, max_moves=60, record_boards=True)
        assert a.moves == 60
        same_play(a, b)


# --- record_boards ---

def nibbles(b):
    return [(b >> (4 * i)) & 0xF for i in range(16)]


@pytest.mark.parametrize("name", ["corner", "lookahead-1", "lookahead-2:no-corner"])
def test_record_boards_content(name):
    seed = 3
    cap = 150
    rec = play_game(make_bot(name, seed=seed), seed, max_moves=cap, record_boards=True)
    assert rec.boards is not None
    assert len(rec.boards) == rec.moves
    assert rec.boards[0] == Game(seed).board
    bot = make_bot(name, seed=seed)
    for i in range(len(rec.boards) - 1):
        b = rec.boards[i]
        d = bot.choose_move(b)
        assert d in legal_moves(b)
        moved, _ = move(b, d)
        assert moved != b
        nxt = rec.boards[i + 1]
        diff = [(x, y) for x, y in zip(nibbles(moved), nibbles(nxt)) if x != y]
        assert len(diff) == 1
        assert diff[0][0] == 0 and diff[0][1] in (1, 2)


def test_record_boards_replay_with_game_seed():
    # Replaying the chosen moves on a fresh Game(seed) hits the recorded boards.
    seed = 5
    bot = make_bot("lookahead-1")
    rec = play_game(bot, seed, max_moves=80, record_boards=True)
    g = Game(seed)
    for b in rec.boards:
        assert g.board == b
        g.step(make_bot("lookahead-1").choose_move(b))


def test_record_boards_off_is_none_and_other_fields_equal():
    on = play_game(make_bot("lookahead-1"), 2, record_boards=True)
    off = play_game(make_bot("lookahead-1"), 2)
    assert off.boards is None
    assert on.boards is not None
    timing = {"total_time_s", "mean_move_time_ms", "max_move_time_ms", "boards"}
    f = lambda r: {k: v for k, v in dataclasses.asdict(r).items() if k not in timing}
    assert f(on) == f(off)


def test_record_boards_zero_moves():
    rec = play_game(make_bot("corner"), 0, max_moves=0, record_boards=True)
    assert rec.boards == ()


def test_record_boards_with_record_times():
    rec = play_game(make_bot("corner"), 0, max_moves=10, record_boards=True, record_times=True)
    assert len(rec.boards) == len(rec.move_times_ms) == 10


@pytest.mark.parametrize("variant", sorted(EXPECTED_WEIGHTS))
def test_variant_bots_choose_legal_moves(variant):
    for depth in (1, 2):
        bot = make_bot(f"lookahead-{depth}:{variant}")
        g = Game(11)
        for _ in range(40 if depth == 2 else 80):
            if g.done:
                break
            d = bot.choose_move(g.board)
            assert d in legal_moves(g.board)
            g.step(d)


@pytest.mark.slow
def test_variant_depth3_legal_capped():
    bot = make_bot("lookahead-3:no-corner")
    g = Game(4)
    for _ in range(25):
        d = bot.choose_move(g.board)
        assert d in legal_moves(g.board)
        g.step(d)
