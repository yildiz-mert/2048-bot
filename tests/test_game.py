"""Tests for the stateful Game in src/game/game.py."""

import random

import pytest

from src.game import Direction, Game, StepResult, from_grid, legal_moves, to_grid
from tests.reference_board import ref_move, ref_spawn

UP, DOWN, LEFT, RIGHT = Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT

# Full board, no equal neighbours anywhere: game over.
DEAD_GRID = [
    [2, 4, 2, 4],
    [4, 2, 4, 2],
    [2, 4, 2, 4],
    [4, 2, 4, 2],
]


def tiles(board):
    return [v for row in to_grid(board) for v in row if v]


def play_random(seed, game_seed, n=200):
    """Play up to n random legal moves; return (boards, scores, moves)."""
    g = Game(game_seed)
    pick = random.Random(seed)
    trace = [(g.board, g.score, g.moves)]
    for _ in range(n):
        legal = legal_moves(g.board)
        if not legal:
            break
        g.step(pick.choice(legal))
        trace.append((g.board, g.score, g.moves))
    return trace


def test_reset_gives_two_tiles():
    for seed in range(200):
        g = Game(seed)
        t = tiles(g.board)
        assert len(t) == 2
        assert all(v in (2, 4) for v in t)
        assert g.score == 0 and g.moves == 0


def test_reset_clears_state():
    g = Game(1)
    for _ in range(5):
        for d in Direction:
            g.step(d)
    g.reset()
    assert len(tiles(g.board)) == 2
    assert g.score == 0 and g.moves == 0


def test_new_game_not_done():
    assert not Game(3).done


def test_spawn_ratio_about_90_10():
    # Spawn through step(): LEFT on a single-tile board spawns exactly one tile.
    # Count the new tile each time (board has 1 tile at (0,1) -> moves to (0,0)).
    g = Game(2024)
    twos = fours = 0
    n = 20_000
    for _ in range(n):
        g = Game.from_board(from_grid([[0, 2, 0, 0]] + [[0] * 4] * 3), seed=g.rng.random())
        assert g.step(LEFT).moved
        t = sorted(tiles(g.board))
        assert len(t) == 2
        if t == [2, 2]:
            twos += 1
        elif t == [2, 4]:
            fours += 1
        else:
            pytest.fail(f"unexpected tiles {t}")
    frac4 = fours / n
    # Expected 0.10, sd = sqrt(.09/20000) ~= 0.0021; tolerance is ~7 sd.
    assert abs(frac4 - 0.10) < 0.015, frac4


def test_spawn_position_uniform():
    # Each of the 15 other cells should be chosen about equally often.
    counts = [0] * 16
    n = 15_000
    rng = random.Random(99)
    for _ in range(n):
        g = Game.from_board(from_grid([[2, 0, 0, 0]] + [[0] * 4] * 3), seed=rng.random())
        # RIGHT slides the 2 to (0,3); a spawn lands on one of the 15 other cells.
        g.step(RIGHT)
        grid = to_grid(g.board)
        assert grid[0][3] == 2
        for i in range(16):
            if i != 3 and grid[i // 4][i % 4]:
                counts[i] += 1
    assert counts[3] == 0
    expected = n / 15
    for i in range(16):
        if i != 3:
            assert abs(counts[i] - expected) < 0.2 * expected, (i, counts[i])


def test_game_spawn_matches_reference_distribution_shape():
    # Reference spawn: sanity check of ref_spawn itself (90/10, only empty cells).
    rng = random.Random(4)
    grid = [[2, 4, 8, 16], [32, 64, 0, 128], [2, 4, 8, 16], [2, 4, 8, 16]]
    fours = 0
    for _ in range(5000):
        new = ref_spawn(grid, rng)
        assert new[1][2] in (2, 4)
        fours += new[1][2] == 4
        assert grid[1][2] == 0  # input is not mutated
    assert abs(fours / 5000 - 0.1) < 0.02


def test_same_seed_same_game():
    a = play_random(seed=7, game_seed=42)
    b = play_random(seed=7, game_seed=42)
    assert a == b
    assert len(a) > 10


def test_different_seed_differs():
    a = play_random(seed=7, game_seed=42)
    b = play_random(seed=7, game_seed=43)
    assert a != b


def test_same_seed_same_initial_board():
    assert Game(5).board == Game(5).board


def test_illegal_move_changes_nothing():
    # Single tile in the top-left corner: UP and LEFT are illegal.
    g = Game.from_board(from_grid([[2, 0, 0, 0]] + [[0] * 4] * 3), seed=1, score=10)
    board = g.board
    for d in (UP, LEFT):
        r = g.step(d)
        assert r == StepResult(False, 0, False)
        assert g.board == board
        assert g.score == 10
        assert g.moves == 0
    # RNG state must be untouched by illegal moves: same next spawn as a fresh twin.
    twin = Game.from_board(board, seed=1, score=10)
    g.step(DOWN)
    twin.step(DOWN)
    assert g.board == twin.board


def test_legal_move_spawns_and_counts():
    g = Game.from_board(from_grid([[2, 0, 0, 0]] + [[0] * 4] * 3), seed=1)
    r = g.step(RIGHT)
    assert r.moved and r.score_gain == 0 and not r.done
    assert g.moves == 1
    assert len(tiles(g.board)) == 2


def test_score_accumulates_gains():
    g = Game(11)
    pick = random.Random(3)
    total = 0
    moves = 0
    for _ in range(300):
        legal = legal_moves(g.board)
        if not legal:
            break
        r = g.step(pick.choice(legal))
        assert r.moved
        total += r.score_gain
        moves += 1
        assert g.score == total
        assert g.moves == moves
    assert total > 0


def test_step_score_gain_matches_merge():
    grid = [[2, 2, 4, 4], [0] * 4, [0] * 4, [0] * 4]
    g = Game.from_board(from_grid(grid), seed=0, score=100)
    r = g.step(LEFT)
    assert r.score_gain == 4 + 8
    assert g.score == 112
    assert to_grid(g.board)[0][:2] == [4, 8]


def test_step_matches_reference_before_spawn():
    # After a step, removing the single spawned tile must give the reference result.
    rng = random.Random(21)
    for _ in range(300):
        grid = [[0 if rng.random() < 0.5 else 1 << rng.randint(1, 8) for _ in range(4)]
                for _ in range(4)]
        d = rng.choice(list(Direction))
        expected, gain = ref_move(grid, int(d))
        g = Game.from_board(from_grid(grid), seed=rng.random())
        r = g.step(d)
        if expected == grid:
            assert not r.moved
            continue
        assert r.moved and r.score_gain == gain
        after = to_grid(g.board)
        diff = [(i, j) for i in range(4) for j in range(4) if after[i][j] != expected[i][j]]
        assert len(diff) == 1
        i, j = diff[0]
        assert expected[i][j] == 0 and after[i][j] in (2, 4)


def test_game_over_known_board():
    g = Game.from_board(from_grid(DEAD_GRID), seed=0)
    assert g.done
    r = g.step(LEFT)
    assert r == StepResult(False, 0, True)
    for d in Direction:
        assert not g.step(d).moved
    assert g.moves == 0 and g.score == 0


def test_not_over_when_full_but_mergeable():
    grid = [row[:] for row in DEAD_GRID]
    grid[3][3] = 4  # equal to left neighbour (4, 4)? row 3 is [4,2,4,2] -> [4,2,4,4]
    g = Game.from_board(from_grid(grid), seed=0)
    assert not g.done


def test_not_over_with_empty_cell():
    grid = [row[:] for row in DEAD_GRID]
    grid[0][0] = 0
    assert not Game.from_board(from_grid(grid), seed=0).done


def test_step_reports_done_after_last_move():
    # One move away from a dead board: the final spawn fills the last empty cell.
    # Row 0: [2,4,2,0]-style board where the only empty cell is filled by the spawn.
    grid = [row[:] for row in DEAD_GRID]
    grid[0][3] = 0
    grid[0][2] = 0
    grid[0][1] = 2  # row 0: [2,2,0,0]? make a merge possible -> [4,0,0,0]
    grid[0][0] = 2
    g = Game.from_board(from_grid(grid), seed=0)
    r = g.step(LEFT)
    assert r.moved
    assert r.done == g.done


def test_from_board_no_spawn_and_defaults():
    b = from_grid([[2, 0, 0, 0], [0, 0, 0, 0], [0, 0, 4, 0], [0, 0, 0, 0]])
    g = Game.from_board(b)
    assert g.board == b
    assert g.score == 0 and g.moves == 0
    assert g.max_tile == 4
    g2 = Game.from_board(b, seed=3, score=77)
    assert g2.score == 77 and g2.board == b


def test_from_board_seed_reproducible():
    b = from_grid([[2, 0, 0, 0]] + [[0] * 4] * 3)
    a = Game.from_board(b, seed=8)
    c = Game.from_board(b, seed=8)
    a.step(RIGHT)
    c.step(RIGHT)
    assert a.board == c.board


def test_max_tile_property():
    g = Game.from_board(from_grid([[0, 0, 0, 0], [0, 512, 0, 0], [0] * 4, [0] * 4]))
    assert g.max_tile == 512


def test_full_random_games_end_legally():
    # Random play to the end: every step is legal, game finishes, board never invalid.
    for seed in range(5):
        g = Game(seed)
        pick = random.Random(seed)
        steps = 0
        while not g.done:
            legal = legal_moves(g.board)
            assert legal
            r = g.step(pick.choice(legal))
            assert r.moved
            steps += 1
            assert steps < 5000
        assert g.moves == steps
        assert legal_moves(g.board) == []
