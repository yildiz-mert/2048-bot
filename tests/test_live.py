"""Tests for Phase 7b: GameStepper, the live server (HTTP and LiveState), human mode."""

import csv
import http.client
import json
import re
import threading
from pathlib import Path

import pytest

from src.bots import make_bot
from src.game import Direction, Game, move
from src.viz import live
from src.viz.live import ApiError, LiveState, MAX_SEED, MAX_SESSIONS, make_server
from src.viz.replay import GameStepper, apply_move, board_to_cells, record_game

ROOT = Path(__file__).resolve().parent.parent
PHASE5 = ROOT / "results" / "phase5_games.csv"
VIEWER = ROOT / "viewer" / "replay.html"
NO_TIME = {"ms", "created", "git_commit"}


def strip_times(obj):
    if isinstance(obj, dict):
        return {k: strip_times(v) for k, v in obj.items() if k not in NO_TIME}
    if isinstance(obj, list):
        return [strip_times(v) for v in obj]
    return obj


def pack(cells):
    return sum(c << (4 * i) for i, c in enumerate(cells))


# ---------------------------------------------------------------- server fixture

class Client:
    def __init__(self, port):
        self.port = port

    def request(self, method, path, body=None, raw=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
            hdrs = {"Content-Type": "application/json"}
            hdrs.update(headers or {})
            conn.request(method, path, body=data, headers=hdrs)
            resp = conn.getresponse()
            payload = resp.read()
            return resp.status, dict(resp.getheaders()), payload
        finally:
            conn.close()

    def json(self, method, path, body=None, raw=None):
        status, headers, payload = self.request(method, path, body, raw)
        return status, json.loads(payload)

    def get(self, path):
        return self.json("GET", path)

    def post(self, path, body=None, raw=None):
        return self.json("POST", path, body, raw)


@pytest.fixture(scope="module")
def client():
    server = make_server(port=0)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        yield Client(server.server_address[1])
    finally:
        server.shutdown()
        server.server_close()
        t.join(timeout=5)


def play_http(client, bots, seed, n=50):
    """Create a session, step until all done; return (create_resp, rounds, final_step_resp)."""
    status, created = client.post("/api/games", {"bots": bots, "seed": seed})
    assert status == 200
    sid = created["id"]
    rounds = []
    while True:
        status, r = client.post(f"/api/games/{sid}/step", {"n": n})
        assert status == 200
        rounds.append(r)
        if all(r["done"]):
            break
    return created, rounds, r


def entries_for(rounds, idx):
    return [s[idx] for r in rounds for s in r["steps"] if s[idx] is not None]


# ---------------------------------------------------------------- 1. GameStepper

@pytest.mark.parametrize("name", ["lookahead-1", "corner", "random"])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_stepper_equals_record_game(name, seed):
    st = GameStepper(name, seed)
    entries = []
    while (e := st.step()) is not None:
        entries.append(e)
    assert st.done
    assert st.step() is None
    g = record_game(name, seed)
    assert strip_times({"m": entries}) == strip_times({"m": g["moves"]})
    d = st.to_game_dict()
    assert strip_times(d) == strip_times(g)


@pytest.mark.skipif(not PHASE5.exists(), reason="results/phase5_games.csv missing")
@pytest.mark.parametrize("name", ["lookahead-1", "corner", "random"])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_record_game_matches_phase5(name, seed):
    with open(PHASE5, newline="") as f:
        row = {(r["bot"], int(r["seed"])): r for r in csv.DictReader(f)}[(name, seed)]
    g = record_game(name, seed)
    assert g["final_score"] == int(row["score"])
    assert len(g["moves"]) == int(row["moves"])
    assert g["max_tile"] == int(row["max_tile"])


def test_to_game_dict_partial_state_consistent():
    st = GameStepper("corner", 3)
    d0 = st.to_game_dict()
    assert d0["moves"] == [] and d0["final_board"] == d0["initial_board"]
    assert d0["final_score"] == 0
    for _ in range(10):
        st.step()
    d = st.to_game_dict()
    assert len(d["moves"]) == 10
    assert not st.done
    assert d["moves"][0]["board"] == d["initial_board"]
    assert d["moves"][-1]["score"] == d["final_score"]
    assert d["final_board"] == board_to_cells(st.game.board)
    assert d["max_tile"] == 1 << max(d["final_board"])
    assert st.initial_board == d["initial_board"]


def test_stepper_attributes():
    st = GameStepper("random", 5)
    assert st.bot_name == "random" and st.seed == 5
    assert st.entries == [] and not st.done


# ---------------------------------------------------------------- 2. HTTP

@pytest.mark.parametrize("name,seed", [("lookahead-1", 1), ("corner", 4), ("random", 2)])
def test_http_full_game_equals_record_game(client, name, seed):
    created, rounds, last = play_http(client, [name], seed)
    assert created["seed"] == seed
    assert created["games"][0]["bot"] == name
    g = record_game(name, seed)
    assert created["games"][0]["initial_board"] == g["initial_board"]
    assert strip_times({"m": entries_for(rounds, 0)}) == strip_times({"m": g["moves"]})
    st = last["state"][0]
    assert st["final_score"] == g["final_score"]
    assert st["final_board"] == g["final_board"]
    assert st["max_tile"] == g["max_tile"]


def test_http_null_seed_reproducible(client):
    status, created = client.post("/api/games", {"bots": ["corner"], "seed": None})
    assert status == 200
    seed = created["seed"]
    assert isinstance(seed, int) and not isinstance(seed, bool) and 0 <= seed <= MAX_SEED
    sid = created["id"]
    while True:
        _, r = client.post(f"/api/games/{sid}/step", {"n": 50})
        if all(r["done"]):
            break
    _, rep1 = client.get(f"/api/games/{sid}/replay")
    created2, rounds2, _ = play_http(client, ["corner"], seed)
    assert created2["games"][0]["initial_board"] == created["games"][0]["initial_board"]
    _, rep2 = client.get(f"/api/games/{created2['id']}/replay")
    assert strip_times(rep1["games"]) == strip_times(rep2["games"])


def test_http_batched_equals_single(client):
    r50 = play_http(client, ["corner", "random"], 6, n=50)[1]
    r1 = play_http(client, ["corner", "random"], 6, n=1)[1]
    for idx in (0, 1):
        assert strip_times({"m": entries_for(r50, idx)}) == strip_times({"m": entries_for(r1, idx)})


def test_http_two_bot_race_done_flags_and_null(client):
    status, created = client.post("/api/games", {"bots": ["random", "lookahead-1"], "seed": 0})
    sid = created["id"]
    assert [g["bot"] for g in created["games"]] == ["random", "lookahead-1"]
    lens = [len(record_game("random", 0)["moves"]), len(record_game("lookahead-1", 0)["moves"])]
    assert lens[0] != lens[1]
    short = 0 if lens[0] < lens[1] else 1
    rounds = []
    while True:
        _, r = client.post(f"/api/games/{sid}/step", {"n": 50})
        rounds.append(r)
        if all(r["done"]):
            break
    flat = [s for r in rounds for s in r["steps"]]
    assert len(flat) == max(lens)
    for i, s in enumerate(flat):
        for idx in (0, 1):
            if i < lens[idx]:
                assert s[idx] is not None
            else:
                assert s[idx] is None
        assert not all(x is None for x in s)
    # done flags: after the shorter game's end, its flag is true while the other is not yet
    assert rounds[-1]["done"] == [True, True]
    # further stepping returns no steps
    _, extra = client.post(f"/api/games/{sid}/step", {"n": 5})
    assert extra["steps"] == [] and extra["done"] == [True, True]


def test_http_done_flags_partial(client):
    # step one move at a time and check done flag turns true exactly at game length
    lens = len(record_game("random", 0)["moves"])
    _, created = client.post("/api/games", {"bots": ["random"], "seed": 0})
    sid = created["id"]
    for i in range(1, lens + 1):
        _, r = client.post(f"/api/games/{sid}/step", {"n": 1})
        assert r["done"] == [i == lens]
        assert len(r["steps"]) == 1 and r["steps"][0][0] is not None


def check_schema(rec):
    assert rec["schema_version"] == 1
    assert isinstance(rec["seed"], int)
    for g in rec["games"]:
        assert len(g["initial_board"]) == 16 and len(g["final_board"]) == 16
        assert g["max_tile"] == 1 << max(g["final_board"])
        total = 0
        for m in g["moves"]:
            assert set(m) >= {"board", "dir", "tiles", "spawn", "gain", "score", "ms"}
            assert m["dir"] in {d.name for d in Direction}
            total += m["gain"]
            assert m["score"] == total
        assert total == g["final_score"]
        if g["moves"]:
            assert g["moves"][0]["board"] == g["initial_board"]
        assert isinstance(g["complete"], bool)
    json.dumps(rec)


def test_http_replay_schema_and_values(client):
    created, rounds, _ = play_http(client, ["lookahead-1", "corner"], 2)
    _, rec = client.get(f"/api/games/{created['id']}/replay")
    check_schema(rec)
    assert rec["seed"] == 2
    assert [g["bot"] for g in rec["games"]] == ["lookahead-1", "corner"]
    for g in rec["games"]:
        assert g["complete"] is True
        ref = record_game(g["bot"], 2)
        assert strip_times(g["moves"]) == strip_times(ref["moves"])
        assert g["final_score"] == ref["final_score"]
        assert g["max_tile"] == ref["max_tile"]
        assert g["final_board"] == ref["final_board"]


def test_http_replay_partial_not_complete(client):
    _, created = client.post("/api/games", {"bots": ["corner"], "seed": 1})
    sid = created["id"]
    client.post(f"/api/games/{sid}/step", {"n": 5})
    _, rec = client.get(f"/api/games/{sid}/replay")
    g = rec["games"][0]
    assert g["complete"] is False and len(g["moves"]) == 5
    assert g["moves"][-1]["score"] == g["final_score"]


def test_http_bots_endpoint(client):
    status, body = client.get("/api/bots")
    assert status == 200
    assert {"random", "corner", "lookahead-1"} <= set(body["bots"])
    assert set(body["default"]) <= set(body["bots"])


@pytest.mark.parametrize("body", [
    {"bots": ["nope"], "seed": 1},
    {"bots": ["corner", "corner", "corner"], "seed": 1},
    {"bots": [], "seed": 1},
    {"bots": "corner", "seed": 1},
    {"bots": [3], "seed": 1},
    {"seed": 1},
    {"bots": ["corner"], "seed": True},
    {"bots": ["corner"], "seed": -1},
    {"bots": ["corner"], "seed": MAX_SEED + 1},
    {"bots": ["corner"], "seed": "5"},
    {"bots": ["corner"], "seed": 1.5},
])
def test_http_bad_new_game_400(client, body):
    status, resp = client.post("/api/games", body)
    assert status == 400
    assert "error" in resp


def test_http_seed_boundaries_accepted(client):
    for seed in (0, MAX_SEED):
        status, resp = client.post("/api/games", {"bots": ["corner"], "seed": seed})
        assert status == 200 and resp["seed"] == seed


@pytest.mark.parametrize("n", [0, 51, -1, True, "3", 1.5, None])
def test_http_bad_step_n_400(client, n):
    _, created = client.post("/api/games", {"bots": ["corner"], "seed": 1})
    status, _ = client.post(f"/api/games/{created['id']}/step", {"n": n})
    assert status == 400


def test_http_step_n_bounds_ok(client):
    _, created = client.post("/api/games", {"bots": ["corner"], "seed": 1})
    for n in (1, 50):
        status, r = client.post(f"/api/games/{created['id']}/step", {"n": n})
        assert status == 200 and len(r["steps"]) == n


@pytest.mark.parametrize("raw", [b"{not json", b"[1,2]", b"\xff\xfe", b'"str"'])
def test_http_bad_json_400(client, raw):
    status, _ = client.post("/api/games", raw=raw)
    assert status == 400
    _, created = client.post("/api/games", {"bots": ["corner"], "seed": 1})
    status, _ = client.post(f"/api/games/{created['id']}/step", raw=raw)
    assert status == 400


def test_http_oversize_body_413(client):
    conn = http.client.HTTPConnection("127.0.0.1", client.port, timeout=30)
    try:
        conn.putrequest("POST", "/api/games")
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(live.MAX_BODY_BYTES + 1))
        conn.endheaders()
        resp = conn.getresponse()
        assert resp.status == 413
        assert resp.getheader("Cache-Control") == "no-store"
    finally:
        conn.close()


def test_http_body_at_limit_not_413(client):
    pad = " " * (live.MAX_BODY_BYTES - 40)
    raw = (json.dumps({"bots": ["corner"], "seed": 1}) + pad).encode()
    assert len(raw) <= live.MAX_BODY_BYTES
    status, _ = client.post("/api/games", raw=raw)
    assert status == 200


def test_http_404s(client):
    for path in ("/nope", "/api/nope", "/api/games/abc/step", "/viewer/replay.html",
                 "/src/viz/live.py", "/../PLAN.md"):
        assert client.request("POST", path, {})[0] == 404, path
    assert client.request("GET", "/nope")[0] == 404
    assert client.request("GET", "/src/viz/live.py")[0] == 404
    assert client.request("GET", "/PLAN.md")[0] == 404
    assert client.request("GET", "/api/games/deadbeef/replay")[0] == 404
    assert client.request("POST", "/api/games/deadbeef/step", {"n": 1})[0] == 404
    assert client.request("POST", "/api/nope", {})[0] == 404
    assert client.request("GET", "/api/human/deadbeef/hint")[0] == 404
    assert client.request("GET", "/api/human/deadbeef/replay")[0] == 404
    assert client.request("POST", "/api/human/deadbeef/move", {"dir": "UP"})[0] == 404


def test_http_wrong_session_kind_404(client):
    _, h = client.post("/api/human", {"seed": 1, "advisor": "corner"})
    _, g = client.post("/api/games", {"bots": ["corner"], "seed": 1})
    assert client.request("POST", f"/api/games/{h['id']}/step", {"n": 1})[0] == 404
    assert client.request("GET", f"/api/human/{g['id']}/hint")[0] == 404


def test_http_game_limit_eviction(client):
    ids = []
    for i in range(MAX_SESSIONS + 1):
        status, c = client.post("/api/games", {"bots": ["corner"], "seed": i})
        assert status == 200
        ids.append(c["id"])
    assert client.request("GET", f"/api/games/{ids[0]}/replay")[0] == 404
    for sid in ids[1:]:
        assert client.request("GET", f"/api/games/{sid}/replay")[0] == 200


def test_http_get_root_serves_viewer(client):
    status, headers, payload = client.request("GET", "/")
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert payload == VIEWER.read_bytes()


def test_http_no_store_on_all_responses(client):
    _, created = client.post("/api/games", {"bots": ["corner"], "seed": 1})
    sid = created["id"]
    reqs = [
        ("GET", "/", None), ("GET", "/api/bots", None),
        ("POST", "/api/games", {"bots": ["corner"], "seed": 1}),
        ("POST", "/api/games", {"bots": []}),
        ("POST", f"/api/games/{sid}/step", {"n": 1}),
        ("GET", f"/api/games/{sid}/replay", None),
        ("GET", "/nope", None),
        ("POST", "/api/human", {"seed": 1, "advisor": "corner"}),
    ]
    for method, path, body in reqs:
        _, headers, _ = client.request(method, path, body)
        assert headers.get("Cache-Control") == "no-store", (method, path)


# ---------------------------------------------------------------- 3. Human mode

def legal_and_illegal(board):
    legal, illegal = [], []
    for d in Direction:
        (legal if move(board, d)[0] != board else illegal).append(d)
    return legal, illegal


@pytest.fixture
def state():
    return LiveState()


def new_human(state, seed=1, advisor="corner"):
    r = state.new_human({"seed": seed, "advisor": advisor})
    return r["id"], r


def current_board(state, sid):
    rep = state.human_replay(sid)["games"][0]
    return pack(rep["final_board"])


def test_human_new_response(state):
    sid, r = new_human(state, 7, "lookahead-1")
    assert r["seed"] == 7 and r["advisor"] == "lookahead-1"
    assert r["initial_board"] == board_to_cells(Game(7).board)
    assert state.new_human({"seed": None, "advisor": "corner"})["seed"] in range(MAX_SEED + 1)


def test_human_illegal_move_changes_nothing(state):
    # find a seed whose initial board has an illegal direction
    for seed in range(50):
        sid, r = new_human(state, seed)
        board = pack(r["initial_board"])
        legal, illegal = legal_and_illegal(board)
        if illegal:
            break
    else:
        pytest.skip("no seed with an illegal opening move")
    before = state.human_replay(sid)
    res = state.human_move(sid, {"dir": illegal[0].name})
    assert res["moved"] is False and res["done"] is False
    after = state.human_replay(sid)
    assert strip_times(before) == strip_times(after)
    assert after["games"][0]["moves"] == []
    # a legal move afterwards still works and matches the engine
    res = state.human_move(sid, {"dir": legal[0].name})
    assert res["moved"] is True


def test_human_legal_move_consistent_with_engine(state):
    sid, r = new_human(state, 3)
    g = Game(3)
    rng_dirs = list(Direction)
    for i in range(40):
        board = pack(state.human_replay(sid)["games"][0]["final_board"])
        legal, _ = legal_and_illegal(board)
        if not legal:
            break
        d = legal[i % len(legal)]
        res = state.human_move(sid, {"dir": d.name})
        assert res["moved"] is True
        e = res["entry"]
        assert e["board"] == board_to_cells(g.board)
        assert e["dir"] == d.name
        result = g.step(d)
        assert e["gain"] == result.score_gain and e["score"] == g.score
        # apply tiles then spawn -> new board
        cells = [0] * 16
        for src, dst, merged in e["tiles"]:
            exp = e["board"][src]
            cells[dst] = exp + 1 if merged else exp
        cell, val = e["spawn"]
        assert cells[cell] == 0
        cells[cell] = val.bit_length() - 1
        assert cells == board_to_cells(g.board)
        assert res["done"] == g.done
    rep = state.human_replay(sid)
    check_schema(rep)
    assert rep["games"][0]["bot"] == "human"
    assert rep["games"][0]["final_board"] == board_to_cells(g.board)
    assert rep["games"][0]["final_score"] == g.score


@pytest.mark.parametrize("advisor", ["corner", "lookahead-1", "lookahead-2"])
def test_human_hint_equals_advisor_choice(state, advisor):
    sid, r = new_human(state, 5, advisor)
    ref = make_bot(advisor, 5)
    g = Game(5)
    for _ in range(15):
        h = state.hint(sid)
        assert h["dir"] == ref.choose_move(g.board).name
        assert h["ms"] >= 0
        d = Direction[h["dir"]]
        res = state.human_move(sid, {"dir": d.name})
        g.step(d)
        assert res["advice"] == h["dir"] and res["agree"] is True


def test_human_repeated_hints_do_not_change_state(state):
    sid, _ = new_human(state, 9, "lookahead-1")
    first = state.hint(sid)
    snap = strip_times(state.human_replay(sid))
    for _ in range(5):
        assert state.hint(sid)["dir"] == first["dir"]
    assert strip_times(state.human_replay(sid)) == snap
    # Next move result identical with or without hints
    sid2, _ = new_human(state, 9, "lookahead-1")
    d = first["dir"]
    a = state.human_move(sid, {"dir": d})
    b = state.human_move(sid2, {"dir": d})
    assert strip_times(a) == strip_times(b)


def test_human_hints_do_not_change_following_game_even_for_random_advisor(state):
    sid1, _ = new_human(state, 4, "random")
    sid2, _ = new_human(state, 4, "random")
    g = Game(4)
    for i in range(10):
        for _ in range(3):
            state.hint(sid1)  # extra hints on session 1 only
        legal, _ = legal_and_illegal(g.board)
        d = legal[i % len(legal)]
        r1 = state.human_move(sid1, {"dir": d.name})
        r2 = state.human_move(sid2, {"dir": d.name})
        g.step(d)
        assert r1["entry"]["board"] == r2["entry"]["board"]
        assert r1["entry"]["spawn"] == r2["entry"]["spawn"]
        assert r1["entry"]["score"] == r2["entry"]["score"]


def test_human_advice_agree_counts(state):
    sid, _ = new_human(state, 2, "corner")
    ref = make_bot("corner", 2)
    g = Game(2)
    agree = 0
    for i in range(30):
        legal, _ = legal_and_illegal(g.board)
        if not legal:
            break
        advice = ref.choose_move(g.board).name
        # alternate: follow advice on even steps, deviate if possible on odd
        if i % 2 == 0 or len(legal) == 1:
            d = Direction[advice]
        else:
            d = next(x for x in legal if x.name != advice)
        res = state.human_move(sid, {"dir": d.name})
        g.step(d)
        assert res["advice"] == advice
        assert res["agree"] == (d.name == advice)
        agree += res["agree"]
        assert res["agreement"] == {"agree": agree, "total": i + 1}


def test_human_illegal_move_not_counted_in_agreement(state):
    for seed in range(50):
        sid, r = new_human(state, seed)
        legal, illegal = legal_and_illegal(pack(r["initial_board"]))
        if illegal:
            break
    state.human_move(sid, {"dir": illegal[0].name})
    res = state.human_move(sid, {"dir": legal[0].name})
    assert res["agreement"]["total"] == 1


def test_human_game_over_hint_null(state):
    sid, _ = new_human(state, 1, "corner")
    rng = __import__("random").Random(0)
    res = None
    for _ in range(5000):
        board = current_board(state, sid)
        legal, _ = legal_and_illegal(board)
        if not legal:
            break
        res = state.human_move(sid, {"dir": rng.choice(legal).name})
    assert res is not None and res["done"] is True
    h = state.hint(sid)
    assert h["dir"] is None
    # moves after game over are rejected as not moved
    assert state.human_move(sid, {"dir": "UP"}) == {"moved": False, "done": True}
    rep = state.human_replay(sid)
    assert rep["games"][0]["complete"] is True
    check_schema(rep)


@pytest.mark.parametrize("body", [{}, {"dir": "up"}, {"dir": "NORTH"}, {"dir": 1}, {"dir": None}, {"dir": ["UP"]}])
def test_human_bad_dir_400_state(state, body):
    sid, _ = new_human(state, 1)
    with pytest.raises(ApiError) as ei:
        state.human_move(sid, body)
    assert ei.value.status == 400
    assert state.human_replay(sid)["games"][0]["moves"] == []


def test_human_bad_dir_http_and_flow(client):
    status, h = client.post("/api/human", {"seed": 3, "advisor": "corner"})
    assert status == 200
    sid = h["id"]
    assert client.post(f"/api/human/{sid}/move", {"dir": "SIDEWAYS"})[0] == 400
    assert client.post(f"/api/human/{sid}/move", {})[0] == 400
    _, hint = client.get(f"/api/human/{sid}/hint")
    assert hint["dir"] in {d.name for d in Direction}
    status, res = client.post(f"/api/human/{sid}/move", {"dir": hint["dir"]})
    assert status == 200 and res["moved"] is True and res["agree"] is True
    assert res["agreement"] == {"agree": 1, "total": 1}
    status, rep = client.get(f"/api/human/{sid}/replay")
    assert status == 200
    check_schema(rep)
    assert len(rep["games"][0]["moves"]) == 1


@pytest.mark.parametrize("body", [
    {"seed": True}, {"seed": -1}, {"seed": MAX_SEED + 1}, {"seed": "1"},
    {"seed": 1, "advisor": "nope"}, {"seed": 1, "advisor": 5},
])
def test_human_bad_new_400(client, body):
    assert client.post("/api/human", body)[0] == 400


def test_sessions_shared_pool_eviction(state=None):
    s = LiveState(max_sessions=3)
    a = s.new_human({"seed": 1, "advisor": "corner"})["id"]
    g1 = s.new_games({"bots": ["corner"], "seed": 1})["id"]
    g2 = s.new_games({"bots": ["corner"], "seed": 2})["id"]
    g3 = s.new_games({"bots": ["corner"], "seed": 3})["id"]
    with pytest.raises(ApiError) as ei:
        s.hint(a)
    assert ei.value.status == 404
    s.replay(g1), s.replay(g2), s.replay(g3)


# ---------------------------------------------------------------- 4. viewer has no external URLs

def test_viewer_has_no_external_urls():
    text = VIEWER.read_text(encoding="utf-8")
    assert not re.search(r"https?://", text, re.I)
    for attr in re.findall(r"""(?:src|href)\s*=\s*["']([^"']*)["']""", text, re.I):
        assert attr.startswith("#") or attr.startswith("data:") or attr == "", attr
    for u in re.findall(r"(?<![\w.])url\(\s*['\"]?([^)'\"]*)", text, re.I):
        assert u.startswith("data:") or u.startswith("#"), u
    assert not re.search(r"@import|<link\b|<script[^>]+src", text, re.I)
    for target in re.findall(r"fetch\(\s*([^),]+)", text):
        t = target.strip()
        assert not re.match(r"""["'`]\s*(?:https?:)?//""", t), t
