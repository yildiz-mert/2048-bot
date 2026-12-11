"""Phase 4 tests: exact expectimax (depth >= 2) of LookaheadBot."""

import random

import pytest

from src.bots import BOT_NAMES, LookaheadBot, make_bot, play_game
from src.bots.heuristics import DEFAULT_WEIGHTS, Weights, evaluate
from src.bots.lookahead_bot import GAME_OVER_VALUE, TIE_BREAK_ORDER
from src.game import (
    Direction,
    Game,
    from_grid,
    is_game_over,
    legal_moves,
    move,
    to_grid,
)

from .reference_expectimax import ref_root_values

UP, DOWN, LEFT, RIGHT = Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT
TOL = 1e-9


# ---------------- board generators -------------------------------------------

def random_grid(rng):
    fill = rng.choice((0.3, 0.6, 0.85, 0.95, 1.0))
    return [
        [2 ** rng.randint(1, 10) if rng.random() < fill else 0 for _ in range(4)]
        for _ in range(4)
    ]


def checker_grid(rng, holes):
    """Nearly dead checkerboard-like grid with a few holes (game-over nodes)."""
    vals = [2, 4, 8, 16]
    g = [[vals[(r + c) % 2 + 2 * ((r // 2 + c // 2) % 2)] for c in range(4)] for r in range(4)]
    cells = rng.sample([(r, c) for r in range(4) for c in range(4)], holes)
    for r, c in cells:
        g[r][c] = 0
    return g


def game_positions(n, seed, sparse_ok=True):
    """Positions sampled along seeded games played by a mix of moves."""
    rng = random.Random(seed)
    out = []
    gseed = 0
    while len(out) < n:
        g = Game(gseed)
        gseed += 1
        helper = LookaheadBot(1)
        while not g.done and len(out) < n:
            if rng.random() < 0.15:
                out.append(g.board)
            d = helper.choose_move(g.board) if rng.random() < 0.8 else rng.choice(legal_moves(g.board))
            g.step(d)
    return out


def mixed_boards(n_total, seed):
    rng = random.Random(seed)
    boards = game_positions(n_total * 2 // 3, seed)
    while len(boards) < n_total:
        if rng.random() < 0.5:
            g = random_grid(rng)
        else:
            g = checker_grid(rng, rng.randint(1, 3))
        boards.append(from_grid(g))
    rng.shuffle(boards)
    return boards


def tie_choice(values):
    best = max(values.values())
    return next(d for d in TIE_BREAK_ORDER if d in values and values[d] == best)


# ---------------- reference comparison ---------------------------------------

def check_against_reference(boards, depth):
    bot = LookaheadBot(depth)
    n_over = 0
    for b in boards:
        ref = ref_root_values(to_grid(b), depth)
        got = bot.root_values(b)
        assert set(int(d) for d in got) == set(ref), "legal root moves differ"
        assert list(got) == [d for d in TIE_BREAK_ORDER if d in got]
        for d, v in got.items():
            assert v == pytest.approx(ref[int(d)], rel=TOL, abs=0), (b, d)
        if not got:
            n_over += 1
            continue
        chosen = bot.choose_move(b)
        assert chosen in got
        # Chosen move must be (numerically) optimal under the reference values.
        assert ref[int(chosen)] >= max(ref.values()) - abs(max(ref.values())) * TOL
        # And agree with the first-best tie-break on the bot's own values.
        assert chosen == tie_choice(got)


def test_depth2_matches_reference():
    boards = mixed_boards(300, seed=2024)
    check_against_reference(boards, 2)
    # The sample must contain game-over nodes inside the search tree.
    crowded = [b for b in boards if sum(v == 0 for r in to_grid(b) for v in r) <= 3]
    assert len(crowded) >= 30


@pytest.mark.slow
def test_depth3_matches_reference():
    rng = random.Random(77)
    boards = [b for b in game_positions(60, 7) if legal_moves(b)]
    boards = [b for b in boards if sum(v == 0 for r in to_grid(b) for v in r) <= 9][:22]
    boards += [from_grid(checker_grid(rng, rng.randint(1, 3))) for _ in range(8)]
    assert len(boards) >= 28
    check_against_reference(boards, 3)


def test_reference_depth1_equals_evaluate():
    """Sanity check of the reference itself against the depth-1 definition."""
    rng = random.Random(3)
    for _ in range(100):
        b = from_grid(random_grid(rng))
        ref = ref_root_values(to_grid(b), 1)
        for d in legal_moves(b):
            assert ref[int(d)] == evaluate(move(b, d)[0], DEFAULT_WEIGHTS)


def test_custom_weights_match_reference():
    w = Weights(3, 0.5, 2, 100)
    bot = LookaheadBot(2, w)
    for b in mixed_boards(30, 5):
        ref = ref_root_values(to_grid(b), 2, w)
        got = bot.root_values(b)
        assert {int(d) for d in got} == set(ref)
        for d, v in got.items():
            assert v == pytest.approx(ref[int(d)], rel=TOL, abs=0)


# ---------------- hand-built boards ------------------------------------------

def test_single_empty_cell_value_is_weighted_average():
    grid = [[2, 2, 4, 8], [16, 32, 64, 128], [256, 512, 1024, 2], [4, 8, 16, 32]]
    b = from_grid(grid)
    after = [[4, 4, 8, 0], [16, 32, 64, 128], [256, 512, 1024, 2], [4, 8, 16, 32]]
    assert to_grid(move(b, LEFT)[0]) == [[4, 4, 8, 0]] + after[1:]
    assert sum(v == 0 for r in after for v in r) == 1

    def v(tile):
        g = [row[:] for row in after]
        g[0][3] = tile
        sb = from_grid(g)
        vals = [
            evaluate(move(sb, d)[0], DEFAULT_WEIGHTS) for d in legal_moves(sb)
        ]
        return max(vals) if vals else GAME_OVER_VALUE

    expected = 0.9 * v(2) + 0.1 * v(4)
    got = LookaheadBot(2).root_values(b)[LEFT]
    assert got == pytest.approx(expected, rel=1e-12)


def test_single_empty_cell_with_dead_spawn_branch():
    """Spawn 2 leaves a move, spawn 4 is dead: value mixes GAME_OVER_VALUE."""
    # After LEFT the only hole is (0,3). A 4 there is dead, a 2 there merges.
    grid = [[2, 2, 8, 16], [4, 16, 32, 64], [16, 32, 64, 128], [32, 64, 128, 256]]
    b = from_grid(grid)
    after = to_grid(move(b, LEFT)[0])
    assert after[0] == [4, 8, 16, 0]
    assert sum(v == 0 for r in after for v in r) == 1
    s2 = [row[:] for row in after]
    s2[0][3] = 2
    s4 = [row[:] for row in after]
    s4[0][3] = 4
    assert not is_game_over(from_grid(s2)) or not is_game_over(from_grid(s4))
    def val(g):
        sb = from_grid(g)
        vals = [evaluate(move(sb, d)[0], DEFAULT_WEIGHTS) for d in legal_moves(sb)]
        return max(vals) if vals else GAME_OVER_VALUE
    expected = 0.9 * val(s2) + 0.1 * val(s4)
    assert LookaheadBot(2).root_values(b)[LEFT] == pytest.approx(expected, rel=1e-12)


def test_all_spawns_dead_gives_game_over_value():
    grid = [[8, 2, 4, 0], [16, 2, 4, 2], [2, 4, 2, 4], [4, 2, 4, 2]]
    b = from_grid(grid)
    after = move(b, RIGHT)[0]
    assert to_grid(after) == [[0, 8, 2, 4], [16, 2, 4, 2], [2, 4, 2, 4], [4, 2, 4, 2]]
    for tile in (2, 4):
        g = to_grid(after)
        g[0][0] = tile
        assert is_game_over(from_grid(g))
    for depth in (2, 3):
        vals = LookaheadBot(depth).root_values(b)
        assert vals[RIGHT] == GAME_OVER_VALUE
    # A move that does not lose outright must beat it.
    vals = LookaheadBot(2).root_values(b)
    assert len(vals) > 1
    assert LookaheadBot(2).choose_move(b) != RIGHT or max(vals.values()) == GAME_OVER_VALUE


def test_game_over_value_is_below_any_real_evaluation():
    assert GAME_OVER_VALUE == -1e9
    rng = random.Random(1)
    for _ in range(300):
        assert evaluate(from_grid(random_grid(rng))) > GAME_OVER_VALUE


# A position where lookahead-1 picks RIGHT, after which a spawn can kill the
# game (spawn leads to a dead board), while lookahead-2 picks UP, which is safe.
TRAP_GRID = [[2, 16, 32, 4], [4, 2, 16, 2], [16, 256, 16, 0], [4, 8, 4, 2]]


def _dead_spawn_count(board):
    g = to_grid(board)
    n = 0
    for r in range(4):
        for c in range(4):
            if g[r][c] == 0:
                for t in (2, 4):
                    h = [row[:] for row in g]
                    h[r][c] = t
                    n += is_game_over(from_grid(h))
    return n


def test_trap_position_lookahead1_falls_in_lookahead2_avoids():
    b = from_grid(TRAP_GRID)
    m1 = LookaheadBot(1).choose_move(b)
    m2 = LookaheadBot(2).choose_move(b)
    assert (m1, m2) == (RIGHT, UP)
    # The move of lookahead-1 can be followed by a spawn that ends the game...
    assert _dead_spawn_count(move(b, m1)[0]) > 0
    # ...while the move of lookahead-2 can not.
    assert _dead_spawn_count(move(b, m2)[0]) == 0
    v = LookaheadBot(2).root_values(b)
    assert v[m2] > v[m1]
    # Reference agrees on the depth-2 preference.
    ref = ref_root_values(TRAP_GRID, 2)
    assert ref[int(m2)] > ref[int(m1)]


# ---------------- transposition table on/off ---------------------------------

def test_tt_on_off_identical_depth2():
    on, off = LookaheadBot(2, use_tt=True), LookaheadBot(2, use_tt=False)
    for b in mixed_boards(500, 11):
        a, c = on.root_values(b), off.root_values(b)
        assert list(a) == list(c)
        assert all(a[d] == c[d] for d in a)  # bit-identical, no tolerance


@pytest.mark.slow
def test_tt_on_off_identical_depth3():
    on, off = LookaheadBot(3, use_tt=True), LookaheadBot(3, use_tt=False)
    for b in mixed_boards(12, 12):
        a, c = on.root_values(b), off.root_values(b)
        assert list(a) == list(c)
        assert all(a[d] == c[d] for d in a)
        if a:
            assert on.choose_move(b) == off.choose_move(b)


# ---------------- construction -----------------------------------------------

@pytest.mark.parametrize("depth", [2, 3, 4])
def test_deeper_bots_construct_and_play_legal_moves(depth):
    bot = LookaheadBot(depth)
    assert bot.name == f"lookahead-{depth}"
    assert bot.depth == depth
    rng = random.Random(depth)
    boards = [from_grid(random_grid(rng)) for _ in range(3 if depth == 4 else 10)]
    boards = [b for b in boards if legal_moves(b)]
    boards.append(Game(depth).board)
    if depth == 4:
        boards = boards[:1] + [from_grid([[2, 4, 8, 16], [4, 8, 16, 32], [8, 16, 32, 64], [0, 0, 2, 4]])]
    for b in boards:
        assert bot.choose_move(b) in legal_moves(b)


@pytest.mark.parametrize("depth", [0, -1, -3])
def test_depth_below_one_still_raises(depth):
    with pytest.raises(ValueError):
        LookaheadBot(depth)


def test_game_over_board_behaviour_depth2():
    dead = from_grid([[2, 4, 2, 4], [4, 2, 4, 2], [2, 4, 2, 4], [4, 2, 4, 2]])
    bot = LookaheadBot(2)
    assert bot.root_values(dead) == {}
    with pytest.raises(ValueError):
        bot.choose_move(dead)


# ---------------- full games -------------------------------------------------

def _play_checking_legality(bot, seed, max_moves=None):
    g = Game(seed)
    n = 0
    while not g.done and (max_moves is None or n < max_moves):
        d = bot.choose_move(g.board)
        assert d in legal_moves(g.board), f"illegal {d} seed {seed} move {n}"
        assert g.step(d).moved
        n += 1
    return n


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_lookahead2_only_legal_moves_full_game(seed):
    assert _play_checking_legality(LookaheadBot(2), seed) > 50


def test_lookahead2_play_game_runner():
    rec = play_game(make_bot("lookahead-2"), seed=5)
    assert rec.bot_name == "lookahead-2" and rec.moves > 50


@pytest.mark.slow
def test_lookahead3_legal_moves_capped_game():
    assert _play_checking_legality(LookaheadBot(3), 0, max_moves=300) > 0
    rec = play_game(make_bot("lookahead-3"), seed=1, max_moves=300)
    assert rec.moves <= 300 and rec.moves > 0


# ---------------- determinism, no state across calls -------------------------

def test_same_board_twice_and_two_instances_agree():
    boards = mixed_boards(40, 21)
    a, b = LookaheadBot(2), LookaheadBot(2)
    for bd in boards:
        v1, v2, v3 = a.root_values(bd), a.root_values(bd), b.root_values(bd)
        assert v1 == v2 == v3
        if v1:
            assert a.choose_move(bd) == a.choose_move(bd) == b.choose_move(bd)


def test_no_state_leaks_between_calls():
    boards = mixed_boards(40, 22)
    warm = LookaheadBot(2)
    for x, y in zip(boards[::2], boards[1::2]):
        warm.root_values(x)
        after_x = warm.root_values(y)
        fresh = LookaheadBot(2).root_values(y)
        assert after_x == fresh
        if fresh:
            assert warm.choose_move(y) == LookaheadBot(2).choose_move(y)


def test_depth3_no_state_leaks_between_calls():
    x, y = game_positions(2, 31)
    warm = LookaheadBot(3)
    warm.root_values(x)
    assert warm.root_values(y) == LookaheadBot(3).root_values(y)


def test_make_bot_instances_play_identically():
    def seq(bot):
        g = Game(9)
        out = []
        for _ in range(40):
            if g.done:
                break
            d = bot.choose_move(g.board)
            out.append(int(d))
            g.step(d)
        return out
    assert seq(make_bot("lookahead-2")) == seq(make_bot("lookahead-2", seed=123))


# ---------------- registry ---------------------------------------------------

def test_registry_names_exact():
    assert BOT_NAMES == ("random", "corner", "lookahead-1", "lookahead-2", "lookahead-3")


@pytest.mark.parametrize("depth", [1, 2, 3])
def test_make_bot_lookahead_depths(depth):
    bot = make_bot(f"lookahead-{depth}")
    assert type(bot) is LookaheadBot
    assert bot.depth == depth and bot.name == f"lookahead-{depth}"


def test_lookahead4_not_registered():
    with pytest.raises(ValueError):
        make_bot("lookahead-4")
