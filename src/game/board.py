"""Stateless 2048 board operations on a 64-bit integer bitboard.

Layout: the board has 16 cells of 4 bits each. Cell ``(r, c)`` with
``r, c`` in ``0..3`` lives at bit offset ``4 * (4 * r + c)``; row 0 occupies
the lowest 16 bits and, within a row, column 0 occupies the lowest nibble.
A nibble stores the tile exponent: 0 is empty, 1 is a 2-tile, 2 is a 4-tile,
..., 15 is a 32768-tile.

Limit: the largest representable tile is 32768 (exponent 15). Two 32768 tiles
are NOT merged (they stay adjacent and unchanged), so the board can never
overflow a nibble.

Moves use lookup tables over all 65,536 possible rows. UP and DOWN are done
by transposing the board, moving left/right, and transposing back.
"""

from __future__ import annotations

from enum import IntEnum

MAX_EXPONENT = 15
MAX_TILE = 1 << MAX_EXPONENT  # 32768
_ROW_MASK = 0xFFFF
_BOARD_MASK = (1 << 64) - 1


class Direction(IntEnum):
    """Move directions. UP moves toward row 0, LEFT toward column 0."""

    UP = 0
    DOWN = 1
    LEFT = 2
    RIGHT = 3


def _move_row_left(cells: list[int]) -> tuple[list[int], int]:
    """Slide and merge a list of 4 exponents toward index 0.

    Returns the new exponents and the score gained.
    """
    tiles = [e for e in cells if e]
    out: list[int] = []
    score = 0
    i = 0
    while i < len(tiles):
        e = tiles[i]
        if i + 1 < len(tiles) and tiles[i + 1] == e and e < MAX_EXPONENT:
            out.append(e + 1)
            score += 1 << (e + 1)
            i += 2
        else:
            out.append(e)
            i += 1
    out.extend([0] * (4 - len(out)))
    return out, score


def _pack(cells: list[int]) -> int:
    """Pack 4 exponents (index 0 = lowest nibble) into a 16-bit row."""
    return cells[0] | (cells[1] << 4) | (cells[2] << 8) | (cells[3] << 12)


def _build_tables() -> (
    tuple[list[int], list[int], list[int], list[int], bytes, bytes]
):
    """Build left/right result-row, score-gain and "row changes" tables.

    The last two tables hold 1 where a left (resp. right) move changes the
    row and 0 otherwise; they let legality checks skip building a new board.
    """
    left = [0] * 65536
    right = [0] * 65536
    left_score = [0] * 65536
    right_score = [0] * 65536
    left_changes = bytearray(65536)
    right_changes = bytearray(65536)
    for row in range(65536):
        cells = [(row >> (4 * i)) & 0xF for i in range(4)]
        new, score = _move_row_left(cells)
        left[row] = _pack(new)
        left_score[row] = score
        new_r, score_r = _move_row_left(cells[::-1])
        right[row] = _pack(new_r[::-1])
        right_score[row] = score_r
        left_changes[row] = left[row] != row
        right_changes[row] = right[row] != row
    return (
        left,
        right,
        left_score,
        right_score,
        bytes(left_changes),
        bytes(right_changes),
    )


(
    _LEFT,
    _RIGHT,
    _LEFT_SCORE,
    _RIGHT_SCORE,
    _LEFT_CHANGES,
    _RIGHT_CHANGES,
) = _build_tables()


def transpose(board: int) -> int:
    """Return the board mirrored along the main diagonal (cell (r,c) <-> (c,r))."""
    a1 = board & 0xF0F00F0FF0F00F0F
    a2 = board & 0x0000F0F00000F0F0
    a3 = board & 0x0F0F00000F0F0000
    a = a1 | (a2 << 12) | (a3 >> 12)
    b1 = a & 0xFF00FF0000FF00FF
    b2 = a & 0x00FF00FF00000000
    b3 = a & 0x00000000FF00FF00
    return b1 | (b2 >> 24) | (b3 << 24)


def _move_horizontal(board: int, table: list[int], scores: list[int]) -> tuple[int, int]:
    """Apply a row table to each of the four rows."""
    new = 0
    gain = 0
    for shift in (0, 16, 32, 48):
        row = (board >> shift) & _ROW_MASK
        new |= table[row] << shift
        gain += scores[row]
    return new, gain


def move(board: int, direction: Direction) -> tuple[int, int]:
    """Apply a move and return ``(new_board, score_gain)``.

    If ``new_board == board`` the move is illegal (nothing moved). No tile is
    spawned here.
    """
    if direction == Direction.LEFT:
        return _move_horizontal(board, _LEFT, _LEFT_SCORE)
    if direction == Direction.RIGHT:
        return _move_horizontal(board, _RIGHT, _RIGHT_SCORE)
    t = transpose(board)
    if direction == Direction.UP:
        new, gain = _move_horizontal(t, _LEFT, _LEFT_SCORE)
    else:
        new, gain = _move_horizontal(t, _RIGHT, _RIGHT_SCORE)
    return transpose(new), gain


def _any_row_changes(board: int, changes: bytes) -> bool:
    """Return True if any of the four rows is flagged in ``changes``."""
    return bool(
        changes[board & _ROW_MASK]
        or changes[(board >> 16) & _ROW_MASK]
        or changes[(board >> 32) & _ROW_MASK]
        or changes[board >> 48]
    )


def legal_moves(board: int) -> list[Direction]:
    """Return the directions that change the board, in Direction order."""
    t = transpose(board)
    result: list[Direction] = []
    if _any_row_changes(t, _LEFT_CHANGES):
        result.append(Direction.UP)
    if _any_row_changes(t, _RIGHT_CHANGES):
        result.append(Direction.DOWN)
    if _any_row_changes(board, _LEFT_CHANGES):
        result.append(Direction.LEFT)
    if _any_row_changes(board, _RIGHT_CHANGES):
        result.append(Direction.RIGHT)
    return result


def is_game_over(board: int) -> bool:
    """Return True if no move changes the board."""
    # Horizontal moves first: they need no transpose.
    if _any_row_changes(board, _LEFT_CHANGES) or _any_row_changes(
        board, _RIGHT_CHANGES
    ):
        return False
    t = transpose(board)
    return not (
        _any_row_changes(t, _LEFT_CHANGES) or _any_row_changes(t, _RIGHT_CHANGES)
    )


def empty_cells(board: int) -> list[int]:
    """Return indices (``4 * r + c``) of empty cells."""
    return [i for i in range(16) if not (board >> (4 * i)) & 0xF]


def count_empty(board: int) -> int:
    """Return the number of empty cells."""
    return len(empty_cells(board))


def max_tile(board: int) -> int:
    """Return the largest tile value (not exponent); 0 for an empty board."""
    best = max((board >> (4 * i)) & 0xF for i in range(16))
    return (1 << best) if best else 0


def to_grid(board: int) -> list[list[int]]:
    """Convert a bitboard to a 4x4 grid of tile values (0 = empty)."""
    grid = []
    for r in range(4):
        row = []
        for c in range(4):
            e = (board >> (4 * (4 * r + c))) & 0xF
            row.append((1 << e) if e else 0)
        grid.append(row)
    return grid


def from_grid(grid: list[list[int]]) -> int:
    """Convert a 4x4 grid of tile values to a bitboard.

    Raises:
        ValueError: if the grid is not 4x4, or a value is not 0 or a power of
            two between 2 and 32768.
    """
    if len(grid) != 4 or any(len(row) != 4 for row in grid):
        raise ValueError("grid must be 4x4")
    board = 0
    for r in range(4):
        for c in range(4):
            v = grid[r][c]
            if v == 0:
                continue
            if v < 2 or v > MAX_TILE or v & (v - 1):
                raise ValueError(f"invalid tile value: {v}")
            board |= (v.bit_length() - 1) << (4 * (4 * r + c))
    return board


def render(board: int) -> str:
    """Return an aligned text grid of the board."""
    return "\n".join(
        " ".join(f"{v if v else '.':>5}" for v in row) for row in to_grid(board)
    )
