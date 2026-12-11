"""Tests for the replay recorder in src/viz/replay.py."""

import csv
import json
import random
from pathlib import Path

import pytest

from src.bots import make_bot, play_game
from src.game import Direction, Game, move
from src.viz import replay as rp
from src.viz.replay import board_to_cells, record_game, record_replay, tile_movements

ROOT = Path(__file__).resolve().parent.parent
PHASE5 = ROOT / "results" / "phase5_games.csv"
DIRS = list(Direction)
NO_TIME = {"ms", "created", "git_commit"}


def pack(cells):
    return sum(e << (4 * i) for i, e in enumerate(cells))


def apply_moves(cells, moves):
    """Apply tile movements to a cell list; return the resulting cell list."""
    out = [0] * 16
    for frm, to, merged in moves:
        e = cells[frm]
        if merged:
            # both members of a pair write the same value; set exponent + 1
            out[to] = e + 1
        else:
            out[to] = e
    return out


def check_movements(board, direction):
    cells = board_to_cells(board)
    moves = tile_movements(board, direction)
    # each nonzero source appears exactly once, no empty sources
    sources = [m[0] for m in moves]
    assert sorted(sources) == [i for i in range(16) if cells[i]]
    # merge structure
    by_to = {}
    for frm, to, merged in moves:
        by_to.setdefault(to, []).append((frm, merged))
    gain = 0
    for to, group in by_to.items():
        if len(group) == 2:
            assert all(m for _, m in group)
            assert cells[group[0][0]] == cells[group[1][0]]
            gain += 1 << (cells[group[0][0]] + 1)
        else:
            assert len(group) == 1 and not group[0][1]
    new, score_gain = move(board, direction)
    assert pack(apply_moves(cells, moves)) == new
    assert gain == score_gain
    return moves


def mv(row, direction=Direction.LEFT):
    """Run tile_movements for a single top row given as exponents."""
    cells = list(row) + [0] * 12
    return tile_movements(pack(cells), direction)


# ---- hand-built boards ----

def test_row_2222_left():
    assert sorted(mv([1, 1, 1, 1])) == [(0, 0, True), (1, 0, True), (2, 1, True), (3, 1, True)]


def test_row_2240_left():
    assert sorted(mv([1, 1, 2, 0])) == [(0, 0, True), (1, 0, True), (2, 1, False)]


def test_row_4044_left():
    assert sorted(mv([2, 0, 2, 2])) == [(0, 0, True), (2, 0, True), (3, 1, False)]


def test_row_4044_right():
    assert sorted(mv([2, 0, 2, 2], Direction.RIGHT)) == [(0, 2, False), (2, 3, True), (3, 3, True)]


def test_row_2222_right():
    assert sorted(mv([1, 1, 1, 1], Direction.RIGHT)) == [(0, 2, True), (1, 2, True), (2, 3, True), (3, 3, True)]


def test_unmoved_tiles_have_from_equal_to():
    assert mv([1, 2, 3, 4]) == [(0, 0, False), (1, 1, False), (2, 2, False), (3, 3, False)]


def test_column_up_and_down():
    cells = [0] * 16
    for r, e in enumerate([1, 1, 0, 2]):
        cells[4 * r] = e
    b = pack(cells)
    assert sorted(tile_movements(b, Direction.UP)) == [(0, 0, True), (4, 0, True), (12, 4, False)]
    assert sorted(tile_movements(b, Direction.DOWN)) == [(0, 8, True), (4, 8, True), (12, 12, False)]


def test_two_max_tiles_do_not_merge():
    moves = mv([15, 15, 0, 0])
    assert moves == [(0, 0, False), (1, 1, False)]
    check_movements(pack([15, 15] + [0] * 14), Direction.LEFT)
    assert sorted(mv([15, 15, 0, 0], Direction.RIGHT)) == [(0, 2, False), (1, 3, False)]


def test_full_board_no_merges():
    cells = [1, 2, 3, 4, 2, 3, 4, 5, 3, 4, 5, 6, 4, 5, 6, 7]
    b = pack(cells)
    for d in DIRS:
        moves = tile_movements(b, d)
        assert len(moves) == 16
        assert all(f == t and not m for f, t, m in moves)
        assert move(b, d)[0] == b


def test_each_tile_merges_once():
    # 4 4 8 -> left gives 8 8, not 16
    moves = sorted(mv([2, 2, 3, 0]))
    assert moves == [(0, 0, True), (1, 0, True), (2, 1, False)]


def test_empty_board():
    assert tile_movements(0, Direction.LEFT) == []


def test_board_to_cells():
    assert board_to_cells(0) == [0] * 16
    assert board_to_cells(pack(list(range(16)))) == list(range(16))


# ---- random boards vs engine ----

def random_board(rng):
    hi = rng.choice([2, 3, 5, 15])
    p = rng.choice([0.3, 0.6, 0.9])
    return pack([rng.randint(1, hi) if rng.random() < p else 0 for _ in range(16)])


def test_movements_match_engine_random_boards():
    rng = random.Random(12345)
    for _ in range(2500):
        b = random_board(rng)
        for d in DIRS:
            check_movements(b, d)


def test_movements_match_engine_with_max_tiles():
    rng = random.Random(99)
    for _ in range(1500):
        cells = [rng.choice([0, 14, 15, 15]) for _ in range(16)]
        b = pack(cells)
        for d in DIRS:
            check_movements(b, d)


# ---- recorded games ----

@pytest.fixture(scope="module")
def rec():
    return record_replay(["random", "lookahead-1"], 3)


def test_schema_and_metadata(rec):
    assert rec["schema_version"] == 1
    assert rec["seed"] == 3
    assert isinstance(rec["created"], str) and len(rec["created"]) == 10
    assert rec["git_commit"] is None or isinstance(rec["git_commit"], str)
    assert isinstance(rec["games"], list) and len(rec["games"]) == 2
    for g in rec["games"]:
        assert isinstance(g["bot"], str)
        assert g["seed"] == 3
        for key in ("initial_board", "final_board"):
            assert len(g[key]) == 16 and all(isinstance(x, int) and 0 <= x <= 15 for x in g[key])
        assert isinstance(g["final_score"], int)
        assert g["max_tile"] == 1 << max(g["final_board"])
        assert len(g["moves"]) > 0
        assert g["moves"][0]["board"] == g["initial_board"]
        for m in g["moves"]:
            assert set(m) >= {"board", "dir", "tiles", "spawn", "gain", "score", "ms"}
            assert len(m["board"]) == 16
            assert m["dir"] in {d.name for d in Direction}
            assert all(len(t) == 3 for t in m["tiles"])
            assert len(m["spawn"]) == 2
            assert isinstance(m["gain"], int) and isinstance(m["score"], int)
            assert isinstance(m["ms"], (int, float)) and m["ms"] >= 0
        assert g["moves"][-1]["score"] == g["final_score"]
    json.dumps(rec)


def test_score_is_cumulative_gain(rec):
    for g in rec["games"]:
        total = 0
        for m in g["moves"]:
            total += m["gain"]
            assert m["score"] == total


def test_spawn_is_on_one_empty_cell(rec):
    for g in rec["games"]:
        for m in g["moves"]:
            cells = m["board"]
            post = apply_moves(cells, [tuple(t) for t in m["tiles"]])
            cell, value = m["spawn"]
            assert value in (2, 4)
            assert post[cell] == 0
            after = list(post)
            after[cell] = value.bit_length() - 1
            assert sum(1 for a, b in zip(post, after) if a != b) == 1


def test_tiles_plus_spawn_give_next_board(rec):
    for g in rec["games"]:
        moves = g["moves"]
        for i, m in enumerate(moves):
            post = apply_moves(m["board"], [tuple(t) for t in m["tiles"]])
            cell, value = m["spawn"]
            post[cell] = value.bit_length() - 1
            expected = moves[i + 1]["board"] if i + 1 < len(moves) else g["final_board"]
            assert post == expected


def test_engine_replay_reproduces_boards(rec):
    for g in rec["games"]:
        game = Game(g["seed"])
        assert board_to_cells(game.board) == g["initial_board"]
        for m in g["moves"]:
            assert board_to_cells(game.board) == m["board"]
            res = game.step(Direction[m["dir"]])
            assert res.moved
            assert res.score_gain == m["gain"]
            assert game.score == m["score"]
        assert board_to_cells(game.board) == g["final_board"]
        assert game.done
        assert game.score == g["final_score"]


def test_games_order_and_same_seed():
    r = record_replay(["lookahead-1", "random", "corner"], 5)
    assert [g["bot"] for g in r["games"]] == ["lookahead-1", "random", "corner"]
    assert all(g["seed"] == 5 for g in r["games"])
    assert len({tuple(g["initial_board"]) for g in r["games"]}) == 1
    r2 = record_replay(["corner", "random"], 5)
    assert [g["bot"] for g in r2["games"]] == ["corner", "random"]


def strip_times(obj):
    if isinstance(obj, dict):
        return {k: strip_times(v) for k, v in obj.items() if k not in NO_TIME}
    if isinstance(obj, list):
        return [strip_times(v) for v in obj]
    return obj


def test_recording_twice_is_identical_except_times():
    a = record_replay(["random", "corner", "lookahead-1"], 4)
    b = record_replay(["random", "corner", "lookahead-1"], 4)
    assert strip_times(a) == strip_times(b)


def test_different_seeds_differ():
    a = record_game("random", 1)
    b = record_game("random", 2)
    assert a["initial_board"] != b["initial_board"] or a["moves"] != b["moves"]


# ---- agreement with play_game and phase 5 results ----

def phase5_rows():
    with open(PHASE5, newline="") as f:
        return {(r["bot"], int(r["seed"])): r for r in csv.DictReader(f)}


@pytest.mark.parametrize("name", ["random", "corner", "lookahead-1"])
@pytest.mark.parametrize("seed", [0, 1, 2, 7])
def test_matches_play_game(name, seed):
    g = record_game(name, seed)
    r = play_game(make_bot(name, seed), seed)
    assert g["final_score"] == r.score
    assert len(g["moves"]) == r.moves
    assert g["max_tile"] == r.max_tile


@pytest.mark.skipif(not PHASE5.exists(), reason="results/phase5_games.csv missing")
@pytest.mark.parametrize("name", ["random", "corner", "lookahead-1", "lookahead-2"])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_matches_phase5_csv(name, seed):
    row = phase5_rows()[(name, seed)]
    g = record_game(name, seed)
    assert g["final_score"] == int(row["score"])
    assert len(g["moves"]) == int(row["moves"])
    assert g["max_tile"] == int(row["max_tile"])


@pytest.mark.slow
@pytest.mark.skipif(not PHASE5.exists(), reason="results/phase5_games.csv missing")
@pytest.mark.parametrize("seed", [0, 2])
def test_matches_phase5_csv_lookahead3(seed):
    row = phase5_rows()[("lookahead-3", seed)]
    g = record_game("lookahead-3", seed)
    assert g["final_score"] == int(row["score"])
    assert len(g["moves"]) == int(row["moves"])
    assert g["max_tile"] == int(row["max_tile"])


# ---- CLI ----

def test_cli_writes_parseable_file_and_creates_dirs(tmp_path, capsys):
    out = tmp_path / "a" / "b" / "replay.json"
    rp.main(["--bots", "random", "corner", "--seed", "2", "--out", str(out)])
    assert out.exists()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["seed"] == 2
    assert [g["bot"] for g in data["games"]] == ["random", "corner"]
    assert strip_times(data) == strip_times(json.loads(json.dumps(record_replay(["random", "corner"], 2))))
    assert "random" in capsys.readouterr().out


def test_cli_requires_arguments(tmp_path):
    with pytest.raises(SystemExit):
        rp.main(["--seed", "1", "--out", str(tmp_path / "x.json")])
