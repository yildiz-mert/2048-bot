"""Tests for the stateless bitboard operations in src/game/board.py."""

import random

import pytest

from src.game import (
    Direction,
    count_empty,
    empty_cells,
    from_grid,
    is_game_over,
    legal_moves,
    max_tile,
    move,
    to_grid,
    transpose,
)
from tests.reference_board import (
    ref_is_game_over,
    ref_legal_moves,
    ref_move,
)

UP, DOWN, LEFT, RIGHT = Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT


def row_board(row, r=0):
    """Board with ``row`` (4 values) in row r, rest empty."""
    g = [[0] * 4 for _ in range(4)]
    g[r] = list(row)
    return from_grid(g)


def col_board(col, c=0):
    g = [[0] * 4 for _ in range(4)]
    for r in range(4):
        g[r][c] = col[r]
    return from_grid(g)


# (row, expected after LEFT, score)
LEFT_CASES = [
    ([2, 2, 2, 0], [4, 2, 0, 0], 4),
    ([2, 2, 2, 2], [4, 4, 0, 0], 8),
    ([4, 4, 8, 0], [8, 8, 0, 0], 8),
    ([0, 0, 0, 2], [2, 0, 0, 0], 0),
    ([2, 0, 2, 0], [4, 0, 0, 0], 4),
    ([2, 4, 2, 4], [2, 4, 2, 4], 0),
    ([4, 2, 2, 0], [4, 4, 0, 0], 4),
    ([2, 2, 4, 4], [4, 8, 0, 0], 12),
    ([8, 4, 2, 2], [8, 4, 4, 0], 4),
    ([0, 0, 0, 0], [0, 0, 0, 0], 0),
]


@pytest.mark.parametrize("row,expected,score", LEFT_CASES)
def test_merge_left(row, expected, score):
    new, gain = move(row_board(row), LEFT)
    assert to_grid(new)[0] == expected
    assert gain == score
    assert all(v == 0 for r in to_grid(new)[1:] for v in r)


@pytest.mark.parametrize("row,expected,score", LEFT_CASES)
def test_merge_right_is_mirror(row, expected, score):
    new, gain = move(row_board(row[::-1]), RIGHT)
    assert to_grid(new)[0] == expected[::-1]
    assert gain == score


@pytest.mark.parametrize("row,expected,score", LEFT_CASES)
def test_merge_up_is_transpose(row, expected, score):
    new, gain = move(col_board(row, c=2), UP)
    got = [to_grid(new)[r][2] for r in range(4)]
    assert got == expected
    assert gain == score


@pytest.mark.parametrize("row,expected,score", LEFT_CASES)
def test_merge_down_is_mirror_transpose(row, expected, score):
    new, gain = move(col_board(row[::-1], c=1), DOWN)
    got = [to_grid(new)[r][1] for r in range(4)]
    assert got == expected[::-1]
    assert gain == score


def test_merge_direction_priority_right():
    # Merging starts from the side moved toward.
    new, gain = move(row_board([0, 2, 2, 2]), RIGHT)
    assert to_grid(new)[0] == [0, 0, 2, 4]
    assert gain == 4


def test_merge_direction_priority_down():
    new, gain = move(col_board([2, 2, 2, 0]), DOWN)
    assert [to_grid(new)[r][0] for r in range(4)] == [0, 0, 2, 4]
    assert gain == 4


def test_each_tile_merges_once():
    new, gain = move(row_board([4, 4, 8, 16]), LEFT)
    assert to_grid(new)[0] == [8, 8, 16, 0]
    assert gain == 8
    new, gain = move(row_board([2, 2, 4, 8]), LEFT)
    assert to_grid(new)[0] == [4, 4, 8, 0]  # 4,4 produced by merge must not merge again
    assert gain == 4


def test_multiple_rows_score_sums():
    g = [[2, 2, 0, 0], [4, 4, 0, 0], [0, 0, 0, 0], [8, 8, 8, 8]]
    new, gain = move(from_grid(g), LEFT)
    assert to_grid(new) == [[4, 0, 0, 0], [8, 0, 0, 0], [0] * 4, [16, 16, 0, 0]]
    assert gain == 4 + 8 + 32


def test_illegal_move_returns_same_board_zero_gain():
    b = row_board([2, 4, 0, 0])
    new, gain = move(b, LEFT)
    assert new == b and gain == 0
    assert LEFT not in legal_moves(b)
    assert RIGHT in legal_moves(b)


def test_empty_board_has_no_moves():
    assert legal_moves(0) == []
    assert is_game_over(0)


def test_move_accepts_plain_int_direction():
    b = row_board([2, 2, 0, 0])
    assert move(b, 2) == move(b, LEFT)


# --- 32768 limit ---

def test_two_32768_do_not_merge():
    b = row_board([32768, 32768, 0, 0])
    new, gain = move(b, LEFT)
    assert new == b and gain == 0
    assert to_grid(new)[0] == [32768, 32768, 0, 0]
    assert LEFT not in legal_moves(b)


def test_32768_pair_blocks_but_others_merge():
    new, gain = move(row_board([32768, 32768, 2, 2]), LEFT)
    assert to_grid(new)[0] == [32768, 32768, 4, 0]
    assert gain == 4


def test_16384_pair_merges_into_32768():
    new, gain = move(row_board([16384, 16384, 0, 0]), LEFT)
    assert to_grid(new)[0] == [32768, 0, 0, 0]
    assert gain == 32768


def test_full_board_of_32768_is_game_over():
    b = from_grid([[32768] * 4 for _ in range(4)])
    assert is_game_over(b)
    assert legal_moves(b) == []


# --- cross-check against the reference ---

def _random_grid(rng):
    p_empty = rng.choice([0.3, 0.5, 0.7])
    return [
        [0 if rng.random() < p_empty else 1 << rng.randint(1, 11) for _ in range(4)]
        for _ in range(4)
    ]


def test_cross_check_move_10000_boards():
    rng = random.Random(12345)
    for _ in range(10_000):
        grid = _random_grid(rng)
        board = from_grid(grid)
        for d in Direction:
            new_b, gain_b = move(board, d)
            new_g, gain_g = ref_move(grid, int(d))
            assert to_grid(new_b) == new_g, (grid, d)
            assert gain_b == gain_g, (grid, d)


def test_cross_check_move_small_alphabet_dense():
    # Few distinct values and few empties produce many merge chains.
    rng = random.Random(777)
    for _ in range(5_000):
        grid = [[rng.choice([0, 2, 4, 8]) for _ in range(4)] for _ in range(4)]
        board = from_grid(grid)
        for d in Direction:
            new_b, gain_b = move(board, d)
            new_g, gain_g = ref_move(grid, int(d))
            assert to_grid(new_b) == new_g, (grid, d)
            assert gain_b == gain_g, (grid, d)


def test_cross_check_legal_moves_and_game_over():
    rng = random.Random(2024)
    saw_over = False
    for i in range(10_000):
        if i % 2:
            grid = _random_grid(rng)
        else:
            grid = [[rng.choice([2, 4, 8, 16]) for _ in range(4)] for _ in range(4)]
        board = from_grid(grid)
        assert [int(d) for d in legal_moves(board)] == ref_legal_moves(grid), grid
        over = is_game_over(board)
        assert over == ref_is_game_over(grid), grid
        saw_over |= over
    assert saw_over  # sanity: sample includes terminal boards


# --- grid conversion ---

def test_grid_round_trip_random():
    rng = random.Random(5)
    for _ in range(1000):
        grid = [[rng.choice([0] + [1 << e for e in range(1, 16)]) for _ in range(4)]
                for _ in range(4)]
        assert to_grid(from_grid(grid)) == grid


def test_board_round_trip_random():
    rng = random.Random(6)
    for _ in range(1000):
        b = rng.getrandbits(64)
        assert from_grid(to_grid(b)) == b


def test_bit_layout():
    g = [[0] * 4 for _ in range(4)]
    g[1][2] = 8  # exponent 3 at offset 4*(4*1+2) = 24
    assert from_grid(g) == 3 << 24
    g = [[0] * 4 for _ in range(4)]
    g[0][0] = 2
    assert from_grid(g) == 1


@pytest.mark.parametrize("bad", [
    [[0] * 4] * 3,                      # 3 rows
    [[0] * 4] * 5,                      # 5 rows
    [[0] * 3 for _ in range(4)],        # short columns
    [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0]],  # ragged
    [[1, 0, 0, 0]] + [[0] * 4 for _ in range(3)],      # 1 is not a tile
    [[3, 0, 0, 0]] + [[0] * 4 for _ in range(3)],      # not a power of two
    [[-2, 0, 0, 0]] + [[0] * 4 for _ in range(3)],     # negative
    [[65536, 0, 0, 0]] + [[0] * 4 for _ in range(3)],  # too large
    [[6, 0, 0, 0]] + [[0] * 4 for _ in range(3)],      # not a power of two
])
def test_from_grid_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        from_grid(bad)


# --- helpers ---

def test_transpose_is_involution():
    rng = random.Random(9)
    for _ in range(2000):
        b = rng.getrandbits(64)
        assert transpose(transpose(b)) == b


def test_transpose_swaps_rows_and_columns():
    rng = random.Random(10)
    for _ in range(500):
        b = rng.getrandbits(64)
        g = to_grid(b)
        t = to_grid(transpose(b))
        assert all(t[c][r] == g[r][c] for r in range(4) for c in range(4))


def test_empty_cells_count_and_max_tile():
    assert empty_cells(0) == list(range(16))
    assert count_empty(0) == 16
    assert max_tile(0) == 0
    g = [[2, 0, 0, 4], [0, 0, 0, 0], [0, 128, 0, 0], [0, 0, 0, 8]]
    b = from_grid(g)
    assert empty_cells(b) == [i for i in range(16) if g[i // 4][i % 4] == 0]
    assert count_empty(b) == 12
    assert max_tile(b) == 128
    full = from_grid([[2] * 4 for _ in range(4)])
    assert empty_cells(full) == [] and count_empty(full) == 0
    assert max_tile(from_grid([[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 32768]])) == 32768


def test_helpers_random_against_grid():
    rng = random.Random(11)
    for _ in range(1000):
        grid = _random_grid(rng)
        b = from_grid(grid)
        flat = [v for row in grid for v in row]
        assert count_empty(b) == flat.count(0)
        assert empty_cells(b) == [i for i, v in enumerate(flat) if v == 0]
        assert max_tile(b) == max(flat)
