"""Lookahead bot: exact expectimax over own moves and random tile spawns.

Search structure for ``depth`` own moves:

* Root: every legal move is applied; its value is the value of the moved board
  with ``depth - 1`` own moves left. Ties go to the first direction in
  :data:`TIE_BREAK_ORDER`.
* After an own move with 0 moves left, the board is scored with
  :func:`evaluate` (no spawn). With moves left, a chance node follows: every
  empty cell is equally likely, and gets a 2 (p = 0.9) or a 4 (p = 0.1).
* After a spawn comes a max node: the best value over the moves that change
  the board. A board with no such move is game over and gets
  :data:`GAME_OVER_VALUE`.

The search is exact (no probability pruning, no score gain). Speedups that do
not change results: a per-``choose_move`` transposition table for chance-node
values and a leaf-evaluation cache, both switched by ``use_tt``.

Value range: for the default weights |evaluate| is far below 1e9. Rough bound:
a row's monotonicity term is at most 3 * 15**4 = 151,875 (really ~1e5), so
eight lines cost at most ~1.2e6 * 47 = ~6e7; smoothness is at most ~1e3 * 30;
empty and corner add at most 16 * 270 + 2000. Hence ``GAME_OVER_VALUE`` is
always worse than any real board.
"""

from __future__ import annotations

from src.game import Direction, move

from .heuristics import DEFAULT_WEIGHTS, Weights, evaluate

# Tie-break order: the first direction in this tuple wins among equal values.
TIE_BREAK_ORDER: tuple[Direction, ...] = (
    Direction.DOWN,
    Direction.LEFT,
    Direction.RIGHT,
    Direction.UP,
)

# Value of a board (after a spawn) on which no move is possible.
GAME_OVER_VALUE = -1e9

_P_TWO = 0.9
_P_FOUR = 0.1
_LOW_BITS = 0x1111111111111111  # lowest bit of every nibble

# Transposition table: one dict (board -> chance value) per depth_left.
_Table = list[dict[int, float]]


class LookaheadBot:
    """Looks ``depth`` own moves ahead with exact expectimax."""

    def __init__(
        self,
        depth: int,
        weights: Weights = DEFAULT_WEIGHTS,
        use_tt: bool = True,
        *,
        name: str | None = None,
    ) -> None:
        """Create the bot; raises ValueError for depth < 1.

        ``use_tt`` toggles the per-move transposition table and leaf cache;
        results are bit-identical either way. ``name`` overrides the default
        bot name ``lookahead-{depth}`` (used for named ablation variants).
        """
        if depth < 1:
            raise ValueError(f"depth must be >= 1, got {depth}")
        self.depth = depth
        self.weights = weights
        self.use_tt = use_tt
        self.name = name if name is not None else f"lookahead-{depth}"

    def root_values(self, board: int) -> dict[Direction, float]:
        """Return the search value of every legal root move.

        Keys are in :data:`TIE_BREAK_ORDER`. Empty if the board is game over.
        No state is kept between calls.
        """
        tables: _Table | None = None
        leaves: dict[int, float] | None = None
        if self.use_tt:
            tables = [{} for _ in range(self.depth)]
            leaves = {}
        values: dict[Direction, float] = {}
        for direction in TIE_BREAK_ORDER:
            new_board, _ = move(board, direction)
            if new_board == board:
                continue
            values[direction] = self._after_move(
                new_board, self.depth - 1, tables, leaves
            )
        return values

    def choose_move(self, board: int) -> Direction:
        """Return the legal move with the best search value."""
        values = self.root_values(board)
        if not values:
            raise ValueError("no legal move: board is game over")
        best_dir: Direction | None = None
        best_value = float("-inf")
        for direction, value in values.items():
            if best_dir is None or value > best_value:  # strict: first wins ties
                best_dir, best_value = direction, value
        assert best_dir is not None
        return best_dir

    def _after_move(
        self,
        board: int,
        depth_left: int,
        tables: _Table | None,
        leaves: dict[int, float] | None,
    ) -> float:
        """Value of a board right after an own move (no spawn yet), with
        ``depth_left`` own moves still to search."""
        if depth_left == 0:
            if leaves is None:
                return evaluate(board, self.weights)
            value = leaves.get(board)
            if value is None:
                value = leaves[board] = evaluate(board, self.weights)
            return value

        table = None
        if tables is not None:
            table = tables[depth_left]
            cached = table.get(board)
            if cached is not None:
                return cached

        # Chance node: empty cells in ascending index order (fixed summation
        # order, so results do not depend on caching).
        x = board | (board >> 1)
        x |= x >> 2
        empty_mask = ~x & _LOW_BITS
        total = 0.0
        n_empty = 0
        max_node = self._max_node
        while empty_mask:
            bit = empty_mask & -empty_mask  # lowest empty nibble, as a 2-tile
            empty_mask ^= bit
            n_empty += 1
            total += (
                _P_TWO * max_node(board | bit, depth_left, tables, leaves)
                + _P_FOUR * max_node(board | (bit << 1), depth_left, tables, leaves)
            )
        value = total / n_empty
        if table is not None:
            table[board] = value
        return value

    def _max_node(
        self,
        board: int,
        depth_left: int,
        tables: _Table | None,
        leaves: dict[int, float] | None,
    ) -> float:
        """Best value over own moves that change ``board`` (``depth_left`` >= 1
        own moves left before moving); ``GAME_OVER_VALUE`` if there is none."""
        best = GAME_OVER_VALUE
        found = False
        after_move = self._after_move
        for direction in TIE_BREAK_ORDER:
            new_board, _ = move(board, direction)
            if new_board == board:
                continue
            value = after_move(new_board, depth_left - 1, tables, leaves)
            if not found or value > best:
                best = value
                found = True
        return best
