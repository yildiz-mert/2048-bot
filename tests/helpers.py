"""Helpers shared between test files."""

from src.game import Game, legal_moves

# Full board, no equal neighbours anywhere: game over.
DEAD_GRID = [
    [2, 4, 2, 4],
    [4, 2, 4, 2],
    [2, 4, 2, 4],
    [4, 2, 4, 2],
]

# Keys that differ between otherwise identical recordings.
NO_TIME = {"ms", "created", "git_commit"}


def strip_times(obj):
    """Return a copy of a nested dict/list structure without timing/provenance keys."""
    if isinstance(obj, dict):
        return {k: strip_times(v) for k, v in obj.items() if k not in NO_TIME}
    if isinstance(obj, list):
        return [strip_times(v) for v in obj]
    return obj


def pack(cells):
    """Pack 16 cell exponents into one integer (4 bits per cell)."""
    return sum(c << (4 * i) for i, c in enumerate(cells))


def play_checked(bot, seed, max_moves=None):
    """Play a game, asserting every chosen move is legal and changes the board.

    Stops when the game is over or after max_moves moves. Returns (game, moves)
    where moves is the list of chosen directions as ints.
    """
    g = Game(seed)
    moves = []
    while not g.done and (max_moves is None or len(moves) < max_moves):
        legal = legal_moves(g.board)
        assert legal, "game not done but no legal moves"
        d = bot.choose_move(g.board)
        assert d in legal, f"illegal move {d} (game seed {seed}, move {len(moves)})"
        assert g.step(d).moved
        moves.append(int(d))
    if g.done:
        assert not legal_moves(g.board)
    return g, moves
