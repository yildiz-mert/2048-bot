"""Tests for play_game and GameRecord in src/bots/runner.py."""

import dataclasses

import pytest

from src.bots import CornerBot, GameRecord, RandomBot, make_bot, play_game
from src.bots.runner import MILESTONE_TILES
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
                     "total_time_s", "mean_move_time_ms", "max_move_time_ms",
                     "move_times_ms", "first_move_to_tile", "boards"]


# --- record_times and first_move_to_tile ---

def replay_first_moves(bot, seed, max_moves=None):
    """Independent replay: first move count at which max tile >= each milestone."""
    g = Game(seed)
    first = {t: None for t in MILESTONE_TILES}
    n = 0
    while not g.done and (max_moves is None or n < max_moves):
        g.step(bot.choose_move(g.board))
        n += 1
        for t in MILESTONE_TILES:
            if first[t] is None and g.max_tile >= t:
                first[t] = g.moves
    return first


def test_milestone_tiles_constant():
    assert MILESTONE_TILES == (512, 1024, 2048)


def test_record_times_true_consistent():
    rec = play_game(make_bot("lookahead-1"), 0, max_moves=100, record_times=True)
    times = rec.move_times_ms
    assert isinstance(times, tuple)
    assert len(times) == rec.moves == 100
    assert all(t >= 0 for t in times)
    assert sum(times) / 1000 == pytest.approx(rec.total_time_s, rel=1e-6)
    assert sum(times) / len(times) == pytest.approx(rec.mean_move_time_ms, rel=1e-6)
    assert max(times) == pytest.approx(rec.max_move_time_ms, rel=1e-6)


@pytest.mark.parametrize("name", ["corner", "lookahead-1"])
def test_record_times_false_matches_true(name):
    off = play_game(make_bot(name), 3)
    on = play_game(make_bot(name), 3, record_times=True)
    assert off.move_times_ms is None
    assert on.move_times_ms is not None and len(on.move_times_ms) == on.moves
    assert (off.score, off.max_tile, off.moves) == (on.score, on.max_tile, on.moves)
    assert off.first_move_to_tile == on.first_move_to_tile


def test_default_record_times_is_none():
    assert play_game(CornerBot(), 1, max_moves=5).move_times_ms is None


def test_first_move_keys_are_milestones_in_order():
    rec = play_game(CornerBot(), 0, max_moves=10)
    assert tuple(t for t, _ in rec.first_move_to_tile) == MILESTONE_TILES
    assert rec.first_move_to_tile == tuple((t, None) for t in MILESTONE_TILES)


def test_first_move_matches_replay_when_512_reached():
    rec = play_game(make_bot("lookahead-1"), 0)
    expected = replay_first_moves(make_bot("lookahead-1"), 0)
    assert rec.max_tile >= 512
    assert dict(rec.first_move_to_tile) == expected
    assert expected[512] is not None
    assert 1 <= expected[512] <= rec.moves


def test_first_move_matches_replay_when_512_not_reached():
    rec = play_game(make_bot("lookahead-1"), 2)
    expected = replay_first_moves(make_bot("lookahead-1"), 2)
    assert rec.max_tile < 512
    assert dict(rec.first_move_to_tile) == expected
    assert all(v is None for v in expected.values())


def test_first_move_matches_replay_with_truncation():
    rec = play_game(make_bot("lookahead-2"), 2, max_moves=300, record_times=True)
    expected = replay_first_moves(make_bot("lookahead-2"), 2, max_moves=300)
    assert dict(rec.first_move_to_tile) == expected
    assert expected[512] is not None and expected[512] <= 300
    assert expected[1024] is None


def test_first_move_monotone_and_none_consistent():
    for name, seed in (("lookahead-1", 0), ("lookahead-1", 1), ("corner", 4)):
        rec = play_game(make_bot(name), seed)
        vals = [v for _, v in rec.first_move_to_tile]
        reached = [v for v in vals if v is not None]
        assert reached == sorted(reached)
        # once a milestone is unreached, larger ones are unreached too
        seen_none = False
        for v in vals:
            if v is None:
                seen_none = True
            else:
                assert not seen_none
        for t, v in rec.first_move_to_tile:
            assert (v is not None) == (rec.max_tile >= t)


def test_game_record_hashable_with_new_fields():
    rec = play_game(CornerBot(), 0, max_moves=5, record_times=True)
    assert isinstance(hash(rec), int)
    assert len({rec, rec}) == 1
    assert isinstance(hash(play_game(CornerBot(), 0, max_moves=5)), int)


def test_max_moves_truncation_with_record_times():
    rec = play_game(make_bot("lookahead-1"), 0, max_moves=37, record_times=True)
    assert rec.moves == 37
    assert len(rec.move_times_ms) == 37
    assert rec.first_move_to_tile == tuple((t, None) for t in MILESTONE_TILES)
    zero = play_game(CornerBot(), 0, max_moves=0, record_times=True)
    assert zero.moves == 0 and zero.move_times_ms == ()
