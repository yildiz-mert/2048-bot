"""Tests for LookaheadBot (Phase 3: depth 1 only).

The depth >= 2 NotImplementedError test is isolated in
``test_depth_two_or_more_not_implemented_yet``; Phase 4 should replace it.
"""

import random

import pytest

from src.bots import LookaheadBot
from src.bots.heuristics import DEFAULT_WEIGHTS, Weights, evaluate
from src.game import Direction, Game, from_grid, legal_moves, move

UP, DOWN, LEFT, RIGHT = Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT
TIE_ORDER = [DOWN, LEFT, RIGHT, UP]

DEAD_GRID = [[2, 4, 2, 4], [4, 2, 4, 2], [2, 4, 2, 4], [4, 2, 4, 2]]


def random_board(rng):
    fill = rng.choice((0.15, 0.4, 0.7, 0.95))
    grid = [
        [2 ** rng.randint(1, 11) if rng.random() < fill else 0 for _ in range(4)]
        for _ in range(4)
    ]
    return from_grid(grid)


def brute_force_best_value(board, weights):
    return max(evaluate(move(board, d)[0], weights) for d in legal_moves(board))


# ---------------- construction -----------------------------------------------

def test_name_and_protocol():
    bot = LookaheadBot(1)
    assert bot.name == "lookahead-1"
    assert bot.depth == 1
    assert callable(bot.choose_move) and isinstance(bot.name, str)


@pytest.mark.parametrize("depth", [0, -1, -5])
def test_depth_below_one_raises_value_error(depth):
    with pytest.raises(ValueError):
        LookaheadBot(depth)


def test_depth_two_or_more_not_implemented_yet():
    # Phase 4 implements expectimax: update or remove this test then.
    for depth in (2, 3, 5):
        with pytest.raises(NotImplementedError):
            LookaheadBot(depth)


# ---------------- legality ---------------------------------------------------

@pytest.mark.parametrize("seed", range(5))
def test_only_legal_moves_over_full_games(seed):
    bot = LookaheadBot(1)
    g = Game(seed)
    n = 0
    while not g.done:
        legal = legal_moves(g.board)
        d = bot.choose_move(g.board)
        assert d in legal, f"illegal {d} seed {seed} move {n}"
        assert g.step(d).moved
        n += 1
    assert n > 0


def test_game_over_board_raises():
    with pytest.raises(ValueError):
        LookaheadBot(1).choose_move(from_grid(DEAD_GRID))


# ---------------- optimality -------------------------------------------------

@pytest.mark.parametrize("weights", [
    DEFAULT_WEIGHTS, Weights(1, 1, 1, 1), Weights(0, 5, 0, 0), Weights(3, 0, 2, 100),
])
def test_chosen_move_has_best_evaluate_of_post_move_board(weights):
    rng = random.Random(99)
    bot = LookaheadBot(1, weights)
    checked = 0
    while checked < 1500:
        b = random_board(rng)
        legal = legal_moves(b)
        if not legal:
            continue
        checked += 1
        d = bot.choose_move(b)
        assert d in legal
        chosen = evaluate(move(b, d)[0], weights)
        assert chosen == brute_force_best_value(b, weights)


def test_choose_move_matches_brute_force_with_tie_break():
    """First maximal direction in DOWN, LEFT, RIGHT, UP order must win."""
    rng = random.Random(5)
    bot = LookaheadBot(1)
    for _ in range(1500):
        b = random_board(rng)
        legal = legal_moves(b)
        if not legal:
            continue
        values = {d: evaluate(move(b, d)[0], DEFAULT_WEIGHTS) for d in legal}
        best = max(values.values())
        expected = next(d for d in TIE_ORDER if d in values and values[d] == best)
        assert bot.choose_move(b) == expected


# ---------------- tie-break --------------------------------------------------

def test_tie_break_order_all_values_equal():
    """With all weights 0 every move ties; the first legal in order wins."""
    bot = LookaheadBot(1, Weights(0, 0, 0, 0))
    rng = random.Random(11)
    seen = set()
    for _ in range(1000):
        b = random_board(rng)
        legal = legal_moves(b)
        if not legal:
            continue
        expected = next(d for d in TIE_ORDER if d in legal)
        assert bot.choose_move(b) == expected
        seen.add(expected)
    assert {DOWN, LEFT, RIGHT} <= seen


def test_tie_break_up_when_only_legal():
    b = from_grid([[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [2, 4, 8, 16]])
    assert set(legal_moves(b)) == {UP}
    assert LookaheadBot(1, Weights(0, 0, 0, 0)).choose_move(b) == UP


def test_tie_break_symmetric_board_prefers_down():
    # A lone tile in the centre: all four moves give equal evaluate by symmetry
    # only for some weights; with zero weights the order alone decides.
    b = from_grid([[0, 0, 0, 0], [0, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
    assert set(legal_moves(b)) == set(TIE_ORDER)
    assert LookaheadBot(1, Weights(0, 0, 0, 0)).choose_move(b) == DOWN


def test_tie_break_when_down_illegal():
    # Tile already at the bottom-left: DOWN and LEFT are illegal.
    b = from_grid([[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [2, 0, 0, 0]])
    assert set(legal_moves(b)) == {RIGHT, UP}
    assert LookaheadBot(1, Weights(0, 0, 0, 0)).choose_move(b) == RIGHT


# ---------------- determinism ------------------------------------------------

def play(seed, bot):
    g = Game(seed)
    moves = []
    while not g.done:
        d = bot.choose_move(g.board)
        moves.append(int(d))
        g.step(d)
    return moves, g.score, g.board


def test_deterministic_across_runs_and_instances():
    a = play(3, LookaheadBot(1))
    b = play(3, LookaheadBot(1))
    assert a == b
    bot = LookaheadBot(1)
    assert play(3, bot) == play(3, bot) == a  # no hidden state between games


def test_choose_move_pure_for_same_board():
    bot = LookaheadBot(1)
    rng = random.Random(2)
    for _ in range(200):
        b = random_board(rng)
        if legal_moves(b):
            assert bot.choose_move(b) == bot.choose_move(b)
