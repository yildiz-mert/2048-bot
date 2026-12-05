"""Tests for play_game and GameRecord in src/bots/runner.py."""

import dataclasses

import pytest

from src.bots import CornerBot, GameRecord, RandomBot, play_game
from src.game import Direction, Game, legal_moves

TIMING = {"total_time_s", "mean_move_time_ms", "max_move_time_ms"}


def strip(rec):
    d = dataclasses.asdict(rec)
    return {k: v for k, v in d.items() if k not in TIMING}


def manual(bot, seed):
    g = Game(seed)
    while not g.done:
        g.step(bot.choose_move(g.board))
    return g


def test_random_record_reproducible():
    for seed in range(5):
        a = play_game(RandomBot(42), seed)
        b = play_game(RandomBot(42), seed)
        assert strip(a) == strip(b)


def test_corner_record_deterministic():
    for seed in range(5):
        assert strip(play_game(CornerBot(), seed)) == strip(play_game(CornerBot(), seed))


@pytest.mark.parametrize("make", [lambda s: RandomBot(s), lambda s: CornerBot()])
def test_record_matches_manual_replay(make):
    for seed in range(5):
        rec = play_game(make(seed), seed)
        g = manual(make(seed), seed)
        assert rec.score == g.score
        assert rec.max_tile == g.max_tile
        assert rec.moves == g.moves
        assert rec.seed == seed
        assert rec.bot_name == make(seed).name
        assert g.done and not legal_moves(g.board)


def test_max_moves_stops_early():
    rec = play_game(CornerBot(), 1, max_moves=10)
    assert rec.moves == 10
    full = play_game(CornerBot(), 1)
    assert full.moves > 10


def test_max_moves_larger_than_game():
    full = play_game(CornerBot(), 2)
    capped = play_game(CornerBot(), 2, max_moves=10**6)
    assert strip(full) == strip(capped)


def test_timing_fields():
    rec = play_game(RandomBot(3), 3)
    assert rec.total_time_s >= 0
    assert rec.mean_move_time_ms >= 0
    assert rec.max_move_time_ms >= 0
    assert rec.mean_move_time_ms <= rec.max_move_time_ms
    assert rec.mean_move_time_ms * rec.moves / 1000 == pytest.approx(rec.total_time_s)


def test_zero_moves_timing_is_zero():
    rec = play_game(CornerBot(), 0, max_moves=0)
    assert rec.moves == 0
    assert rec.mean_move_time_ms == 0.0
    assert rec.max_move_time_ms == 0.0
    assert rec.total_time_s == 0.0
    assert rec.score == 0


def test_illegal_move_raises():
    # Play legal moves until some move is illegal, then return it.
    class BadBot:
        name = "bad"

        def choose_move(self, board):
            legal = legal_moves(board)
            for d in Direction:
                if d not in legal:
                    return d
            return legal[0]

    with pytest.raises(RuntimeError):
        play_game(BadBot(), 0)


def test_game_record_is_dataclass_with_fields():
    names = [f.name for f in dataclasses.fields(GameRecord)]
    assert names == ["bot_name", "seed", "score", "max_tile", "moves",
                     "total_time_s", "mean_move_time_ms", "max_move_time_ms"]
