"""Lookahead bot: searches own moves and scores boards with the heuristic."""

from __future__ import annotations

from src.game import Direction, legal_moves, move

from .heuristics import DEFAULT_WEIGHTS, Weights, evaluate

# Tie-break order: the first direction in this tuple wins among equal values.
TIE_BREAK_ORDER: tuple[Direction, ...] = (
    Direction.DOWN,
    Direction.LEFT,
    Direction.RIGHT,
    Direction.UP,
)


class LookaheadBot:
    """Looks ``depth`` own moves ahead. Phase 3 supports depth 1 only."""

    def __init__(self, depth: int, weights: Weights = DEFAULT_WEIGHTS) -> None:
        """Create the bot; raises ValueError for depth < 1 and
        NotImplementedError for depth >= 2 (expectimax arrives in Phase 4)."""
        if depth < 1:
            raise ValueError(f"depth must be >= 1, got {depth}")
        if depth >= 2:
            raise NotImplementedError(
                "lookahead depth >= 2 (expectimax) is implemented in Phase 4"
            )
        self.depth = depth
        self.weights = weights
        self.name = f"lookahead-{depth}"

    def choose_move(self, board: int) -> Direction:
        """Return the legal move with the best search value."""
        legal = set(legal_moves(board))
        if not legal:
            raise ValueError("no legal move: board is game over")
        best_dir: Direction | None = None
        best_value = float("-inf")
        for direction in TIE_BREAK_ORDER:
            if direction not in legal:
                continue
            new_board, _ = move(board, direction)
            value = self._search(new_board, self.depth - 1)
            if best_dir is None or value > best_value:  # strict: first wins ties
                best_dir, best_value = direction, value
        assert best_dir is not None
        return best_dir

    def _search(self, board: int, depth_left: int) -> float:
        """Value of a board reached after an own move, with ``depth_left``
        own moves still to search. Phase 4 adds the chance node here."""
        if depth_left == 0:
            return evaluate(board, self.weights)
        raise NotImplementedError("expectimax is implemented in Phase 4")
