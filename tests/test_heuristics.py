"""Tests for src/bots/heuristics.py: each term, a naive reference, weights."""

import random

import pytest

from src.bots.heuristics import (
    DEFAULT_WEIGHTS,
    Weights,
    corner_term,
    empty_term,
    evaluate,
    monotonicity_term,
    smoothness_term,
)
from src.game import from_grid


def board_from_exps(exps):
    """Build a bitboard from a 4x4 grid of exponents (0 = empty)."""
    return from_grid([[0 if e == 0 else 2 ** e for e in row] for row in exps])


# ---------------- naive grid-based reference (independent of the tables) ----

def lines(exps):
    cols = [[exps[r][c] for r in range(4)] for c in range(4)]
    return [list(r) for r in exps] + cols


def ref_empty(exps):
    return sum(1 for row in exps for e in row if e == 0)


def ref_mono(exps):
    total = 0
    for line in lines(exps):
        dec = inc = 0
        for i in range(1, 4):
            dec += max(0, line[i - 1] ** 4 - line[i] ** 4)
            inc += max(0, line[i] ** 4 - line[i - 1] ** 4)
        total += min(dec, inc)
    return total


def ref_smooth(exps):
    total = 0
    for line in lines(exps):
        kept = [e for e in line if e != 0]
        for a, b in zip(kept, kept[1:]):
            total += abs(a - b)
    return total


def ref_corner(exps):
    top = max(max(row) for row in exps)
    if top == 0:
        return 0
    corners = [exps[0][0], exps[0][3], exps[3][0], exps[3][3]]
    return 1 if top in corners else 0


def ref_evaluate(exps, w):
    return (
        w.empty * ref_empty(exps)
        - w.monotonicity * ref_mono(exps)
        - w.smoothness * ref_smooth(exps)
        + w.corner * ref_corner(exps)
    )


def random_exps(rng, fill):
    return [
        [rng.randint(1, 15) if rng.random() < fill else 0 for _ in range(4)]
        for _ in range(4)
    ]


EMPTY = [[0] * 4 for _ in range(4)]
FULL_CHECKER = [[1, 2, 1, 2], [2, 1, 2, 1], [1, 2, 1, 2], [2, 1, 2, 1]]
FULL_SAME = [[3] * 4 for _ in range(4)]


# ---------------- empty ------------------------------------------------------

def test_empty_term_cases():
    assert empty_term(board_from_exps(EMPTY)) == 16
    assert empty_term(board_from_exps(FULL_CHECKER)) == 0
    one = [row[:] for row in EMPTY]
    one[2][1] = 5
    assert empty_term(board_from_exps(one)) == 15
    mixed = [[1, 0, 0, 2], [0, 0, 0, 0], [3, 3, 0, 0], [0, 0, 0, 4]]
    assert empty_term(board_from_exps(mixed)) == 11


# ---------------- monotonicity -----------------------------------------------

def test_mono_empty_and_uniform_boards():
    assert monotonicity_term(board_from_exps(EMPTY)) == 0
    assert monotonicity_term(board_from_exps(FULL_SAME)) == 0


def test_mono_monotone_rows_and_columns_are_zero():
    inc = [[1, 2, 3, 4], [1, 2, 3, 4], [2, 3, 4, 5], [2, 3, 4, 5]]
    assert monotonicity_term(board_from_exps(inc)) == 0
    dec = [[4, 3, 2, 1], [4, 3, 2, 1], [5, 4, 3, 2], [5, 4, 3, 2]]
    assert monotonicity_term(board_from_exps(dec)) == 0


def test_mono_non_monotone_row_hand_value():
    # Row [1,3,2,4] in the top row: fourth powers 1,81,16,256.
    # decreasing penalty 81-16 = 65, increasing penalty 80+240 = 320 -> 65.
    # Columns each hold one tile at the top, so they contribute 0.
    grid = [row[:] for row in EMPTY]
    grid[0] = [1, 3, 2, 4]
    assert monotonicity_term(board_from_exps(grid)) == 65


def test_mono_single_tile_in_middle_of_line_penalised():
    # Row [0,2,0,0]: 16 down then... dec = 16 (2->0), inc = 16 (0->2) -> 16.
    # Column [0,0,0,0] at index1 is [2,0,0,0]-shaped for column 1? Tile at
    # row 0, col 1: column 1 = [2,0,0,0] -> 0; row 0 = [0,2,0,0] -> 16.
    grid = [row[:] for row in EMPTY]
    grid[0][1] = 2
    assert monotonicity_term(board_from_exps(grid)) == 16


def test_mono_non_monotone_beats_monotone():
    mono = [[1, 2, 3, 4]] + [[0] * 4] * 3
    zig = [[1, 4, 2, 3]] + [[0] * 4] * 3
    assert monotonicity_term(board_from_exps(zig)) > monotonicity_term(
        board_from_exps(mono)
    )


# ---------------- smoothness -------------------------------------------------

def test_smooth_basic_values():
    assert smoothness_term(board_from_exps(EMPTY)) == 0
    assert smoothness_term(board_from_exps(FULL_SAME)) == 0
    # Checkerboard 1/2: every neighbour pair differs by 1; 4 rows*3 + 4 cols*3.
    assert smoothness_term(board_from_exps(FULL_CHECKER)) == 24


def test_smooth_row_hand_value():
    grid = [row[:] for row in EMPTY]
    grid[0] = [1, 3, 2, 4]  # 2 + 1 + 2 = 5; columns hold a single tile
    assert smoothness_term(board_from_exps(grid)) == 5


def test_smooth_skips_empties():
    grid = [row[:] for row in EMPTY]
    grid[0] = [1, 0, 0, 3]  # |1-3| = 2 across the gap
    assert smoothness_term(board_from_exps(grid)) == 2
    grid[0] = [0, 5, 0, 5]
    assert smoothness_term(board_from_exps(grid)) == 0
    grid[0] = [2, 0, 7, 0]
    assert smoothness_term(board_from_exps(grid)) == 5


# ---------------- corner -----------------------------------------------------

def test_corner_empty_board_is_zero():
    assert corner_term(board_from_exps(EMPTY)) == 0


@pytest.mark.parametrize("r,c", [(0, 0), (0, 3), (3, 0), (3, 3)])
def test_corner_max_in_each_corner(r, c):
    grid = [[1, 2, 1, 2], [2, 1, 2, 1], [1, 2, 1, 2], [2, 1, 2, 1]]
    grid[r][c] = 9
    assert corner_term(board_from_exps(grid)) == 1


@pytest.mark.parametrize("r,c", [(1, 1), (1, 2), (2, 1), (2, 2), (0, 1), (1, 0),
                                 (3, 2), (2, 3)])
def test_corner_max_not_in_corner(r, c):
    grid = [row[:] for row in EMPTY]
    grid[r][c] = 9
    assert corner_term(board_from_exps(grid)) == 0


def test_corner_ties_for_max():
    # Two tiles share the max exponent: one in the centre, one in a corner.
    grid = [row[:] for row in EMPTY]
    grid[1][1] = 6
    grid[3][3] = 6
    assert corner_term(board_from_exps(grid)) == 1
    # Both in the centre: no corner.
    grid[3][3] = 0
    grid[2][2] = 6
    assert corner_term(board_from_exps(grid)) == 0


def test_corner_smaller_tile_in_corner_does_not_count():
    grid = [row[:] for row in EMPTY]
    grid[0][0] = 3
    grid[1][1] = 8
    assert corner_term(board_from_exps(grid)) == 0


def test_corner_full_uniform_board():
    assert corner_term(board_from_exps(FULL_SAME)) == 1


# ---------------- reference comparison ---------------------------------------

def test_terms_and_evaluate_match_naive_reference_10000_boards():
    rng = random.Random(20481)
    weights_list = [
        DEFAULT_WEIGHTS,
        Weights(1.0, 2.0, 3.0, 4.0),
        Weights(0.5, 0.25, 7.0, 11.0),
    ]
    for i in range(10_000):
        fill = (0.1, 0.4, 0.7, 1.0)[i % 4]  # sparse to dense
        exps = random_exps(rng, fill)
        b = board_from_exps(exps)
        assert empty_term(b) == ref_empty(exps), exps
        assert monotonicity_term(b) == ref_mono(exps), exps
        assert smoothness_term(b) == ref_smooth(exps), exps
        assert corner_term(b) == ref_corner(exps), exps
        w = weights_list[i % 3]
        assert evaluate(b, w) == pytest.approx(ref_evaluate(exps, w))
        assert evaluate(b) == pytest.approx(ref_evaluate(exps, DEFAULT_WEIGHTS))


# ---------------- weights ----------------------------------------------------

TERMS = [
    ("empty", empty_term, 1),
    ("monotonicity", monotonicity_term, -1),
    ("smoothness", smoothness_term, -1),
    ("corner", corner_term, 1),
]


def test_weights_is_frozen():
    with pytest.raises(Exception):
        DEFAULT_WEIGHTS.empty = 1.0  # type: ignore[misc]


@pytest.mark.parametrize("field,term,sign", TERMS)
def test_zero_weight_removes_exactly_its_term(field, term, sign):
    rng = random.Random(7)
    w = Weights(3.0, 5.0, 7.0, 11.0)
    w0 = Weights(**{**w.__dict__, field: 0.0})
    for _ in range(500):
        b = board_from_exps(random_exps(rng, rng.choice((0.2, 0.6, 1.0))))
        full = evaluate(b, w)
        contribution = sign * getattr(w, field) * term(b)
        assert evaluate(b, w0) == pytest.approx(full - contribution)


def test_all_zero_weights_give_zero():
    rng = random.Random(8)
    z = Weights(0, 0, 0, 0)
    for _ in range(300):
        b = board_from_exps(random_exps(rng, rng.random()))
        assert evaluate(b, z) == 0


def test_evaluate_signs_on_known_board():
    w = Weights(1, 1, 1, 1)
    # Row [1,3,2,4] on top: empty 12, mono 65, smooth 5, corner 1 (4 at top-right).
    grid = [row[:] for row in EMPTY]
    grid[0] = [1, 3, 2, 4]
    assert evaluate(board_from_exps(grid), w) == 12 - 65 - 5 + 1
