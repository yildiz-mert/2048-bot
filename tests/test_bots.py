"""Tests for the baseline bots (RandomBot, CornerBot) and the Bot protocol."""

import random

import pytest

from src.bots import Bot, CornerBot, RandomBot
from src.bots.corner_bot import CORNER_PRIORITY
from src.game import Direction, Game, from_grid, legal_moves

UP, DOWN, LEFT, RIGHT = Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT

DEAD_GRID = [
    [2, 4, 2, 4],
    [4, 2, 4, 2],
    [2, 4, 2, 4],
    [4, 2, 4, 2],
]
Z = [0, 0, 0, 0]

SEEDS = list(range(20))


def make_bot(kind, seed):
    return RandomBot(seed) if kind == "random" else CornerBot()


def drive(bot, game_seed):
    """Play a full game manually, asserting every move is legal."""
    g = Game(game_seed)
    n = 0
    while not g.done:
        legal = legal_moves(g.board)
        assert legal, "game not done but no legal moves"
        d = bot.choose_move(g.board)
        assert d in legal, f"illegal move {d} (game seed {game_seed}, move {n})"
        assert g.step(d).moved
        n += 1
    assert not legal_moves(g.board)
    return g


@pytest.mark.parametrize("kind", ["random", "corner"])
def test_all_moves_legal_over_20_games(kind):
    for seed in SEEDS:
        g = drive(make_bot(kind, seed), seed)
        assert g.moves > 0


def test_random_bot_reproducible_per_seed():
    for seed in range(5):
        a = drive(RandomBot(seed + 100), seed)
        b = drive(RandomBot(seed + 100), seed)
        assert (a.board, a.score, a.moves) == (b.board, b.score, b.moves)


def test_random_bot_seed_changes_play():
    results = {(drive(RandomBot(s), 7).score) for s in range(6)}
    assert len(results) > 1


def test_corner_bot_deterministic():
    for seed in range(5):
        a = drive(CornerBot(), seed)
        b = drive(CornerBot(), seed)
        assert (a.board, a.score, a.moves) == (b.board, b.score, b.moves)


def test_random_bot_varies_and_is_legal():
    bot = RandomBot(1)
    chosen = set()
    g = Game(3)
    for _ in range(300):
        if g.done:
            g = Game(random.Random(0).random())
        legal = legal_moves(g.board)
        d = bot.choose_move(g.board)
        assert d in legal
        chosen.add(d)
        g.step(d)
    assert len(chosen) > 1


def test_random_bot_roughly_uniform_on_fixed_board():
    board = from_grid([[0, 2, 0, 0], Z, Z, Z])  # all four moves legal? check
    legal = legal_moves(board)
    assert len(legal) >= 2
    bot = RandomBot(5)
    counts = {d: 0 for d in legal}
    n = 4000
    for _ in range(n):
        counts[bot.choose_move(board)] += 1
    for c in counts.values():
        assert abs(c / n - 1 / len(legal)) < 0.05


def test_random_bot_single_legal_move():
    # Full bottom row, rest empty: only UP is legal.
    board = from_grid([Z, Z, Z, [2, 4, 2, 4]])
    assert legal_moves(board) == [UP] or set(legal_moves(board)) == {UP}
    for s in range(10):
        assert RandomBot(s).choose_move(board) == UP


def test_corner_priority_constant():
    assert CORNER_PRIORITY == (DOWN, LEFT, RIGHT, UP)


def test_corner_down_when_legal():
    board = from_grid([[0, 2, 0, 0], Z, Z, Z])
    assert DOWN in legal_moves(board)
    assert CornerBot().choose_move(board) == DOWN


def test_corner_left_when_down_illegal():
    board = from_grid([Z, Z, Z, [0, 0, 0, 2]])
    legal = set(legal_moves(board))
    assert DOWN not in legal and LEFT in legal
    assert CornerBot().choose_move(board) == LEFT


def test_corner_right_when_only_right_up():
    board = from_grid([Z, Z, Z, [2, 0, 0, 0]])
    assert set(legal_moves(board)) == {RIGHT, UP}
    assert CornerBot().choose_move(board) == RIGHT


def test_corner_up_when_only_up():
    board = from_grid([Z, Z, Z, [2, 4, 2, 4]])
    assert set(legal_moves(board)) == {UP}
    assert CornerBot().choose_move(board) == UP


def test_corner_raises_on_game_over():
    board = from_grid(DEAD_GRID)
    assert not legal_moves(board)
    with pytest.raises(ValueError):
        CornerBot().choose_move(board)


@pytest.mark.parametrize("bot", [RandomBot(0), CornerBot()])
def test_bot_protocol_attributes(bot):
    assert isinstance(bot.name, str) and bot.name
    assert callable(bot.choose_move)
    assert isinstance(bot.choose_move(Game(0).board), Direction)


def test_bot_names():
    assert RandomBot(0).name == "random"
    assert CornerBot().name == "corner"
    assert Bot is not None
