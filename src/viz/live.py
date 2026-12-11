"""Live play server for the replay viewer (standard library only).

Start it with::

    python -m src.viz.live [--port 8048] [--host 127.0.0.1] [--no-browser]

The client drives the pace: every request advances a game by a bounded number
of moves, so no background threads are needed. All session state lives in a
:class:`LiveState` guarded by one lock; it can be used without HTTP.
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import threading
import time
import webbrowser
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from src.bots.registry import BOT_NAMES, make_bot
from src.game import Direction, Game, move
from src.viz.replay import GameStepper, apply_move, board_to_cells, make_replay

MAX_SESSIONS = 8
MAX_BODY_BYTES = 64 * 1024
MAX_STEP = 50
MAX_SEED = 2**32 - 1
DEFAULT_BOTS = ["lookahead-2", "lookahead-3"]
DEFAULT_ADVISOR = "lookahead-3"
VIEWER_PATH = Path(__file__).resolve().parents[2] / "viewer" / "replay.html"


class ApiError(Exception):
    """An error that maps to an HTTP status code and a JSON message."""

    def __init__(self, status: int, message: str) -> None:
        """Store the HTTP ``status`` and the human-readable ``message``."""
        super().__init__(message)
        self.status = status
        self.message = message


def _bad(message: str) -> ApiError:
    """Return a 400 error."""
    return ApiError(400, message)


def _parse_seed(value: object) -> int:
    """Validate a seed (None draws a fresh random one)."""
    if value is None:
        return secrets.randbelow(2**32)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _bad("seed must be an integer or null")
    if not 0 <= value <= MAX_SEED:
        raise _bad(f"seed must be in 0..{MAX_SEED}")
    return value


def _check_bot(name: object, seed: int) -> str:
    """Return ``name`` if ``make_bot`` accepts it, else raise a 400."""
    if not isinstance(name, str):
        raise _bad("bot names must be strings")
    try:
        make_bot(name, seed)
    except ValueError as exc:
        raise _bad(str(exc)) from None
    return name


class _GamesSession:
    """One or two bots playing the same seed on a shared move counter."""

    def __init__(self, bots: list[str], seed: int) -> None:
        """Create one stepper per bot name."""
        self.seed = seed
        self.steppers = [GameStepper(name, seed) for name in bots]


class _HumanSession:
    """A human game with a separate advisor bot that never touches the game."""

    def __init__(self, seed: int, advisor: str) -> None:
        """Create the game and the advisor instance."""
        self.seed = seed
        self.advisor_name = advisor
        self.game = Game(seed)
        self.advisor = make_bot(advisor, seed)
        self.initial_board = board_to_cells(self.game.board)
        self.entries: list[dict] = []
        self.agree = 0
        self._hint_cache: tuple[int, str | None, float] | None = None

    def hint(self) -> tuple[str | None, float]:
        """Return the advisor's ``(direction name, ms)`` for the current board.

        The result is cached per board, so asking for a hint and then moving
        calls the advisor once. For deterministic bots this equals calling it
        again; for ``random`` the advisor RNG advances once per distinct board.
        """
        board = self.game.board
        cache = self._hint_cache
        if cache is not None and cache[0] == board:
            return cache[1], cache[2]
        if self.game.done:
            result: tuple[str | None, float] = (None, 0.0)
        else:
            start = time.perf_counter()
            direction = self.advisor.choose_move(board)
            result = (direction.name, round((time.perf_counter() - start) * 1000, 3))
        self._hint_cache = (board, result[0], result[1])
        return result

    def to_game_dict(self) -> dict:
        """Return the replay dict of the human game as played so far."""
        return {
            "bot": "human",
            "seed": self.seed,
            "initial_board": self.initial_board,
            "final_board": board_to_cells(self.game.board),
            "final_score": self.game.score,
            "max_tile": self.game.max_tile,
            "moves": self.entries,
            "complete": self.game.done,
        }


class LiveState:
    """All live sessions; every public method takes the lock and is HTTP-free."""

    def __init__(self, max_sessions: int = MAX_SESSIONS) -> None:
        """Create an empty state holding at most ``max_sessions`` sessions."""
        self.max_sessions = max_sessions
        self._lock = threading.Lock()
        self._sessions: OrderedDict[str, _GamesSession | _HumanSession] = OrderedDict()

    # -- helpers (lock must be held) --

    def _add(self, session: _GamesSession | _HumanSession) -> str:
        """Register a session, evicting the oldest ones beyond the limit."""
        while len(self._sessions) >= self.max_sessions:
            self._sessions.popitem(last=False)
        sid = secrets.token_hex(6)
        self._sessions[sid] = session
        return sid

    def _games(self, sid: str) -> _GamesSession:
        """Look up a bot-games session or raise 404."""
        s = self._sessions.get(sid)
        if not isinstance(s, _GamesSession):
            raise ApiError(404, f"unknown game id {sid!r}")
        return s

    def _human(self, sid: str) -> _HumanSession:
        """Look up a human session or raise 404."""
        s = self._sessions.get(sid)
        if not isinstance(s, _HumanSession):
            raise ApiError(404, f"unknown human game id {sid!r}")
        return s

    # -- public API --

    @staticmethod
    def bots() -> dict:
        """Return the available bot names and the default pairing."""
        return {"bots": list(BOT_NAMES), "default": list(DEFAULT_BOTS)}

    def new_games(self, body: dict) -> dict:
        """Create a session with one or two bots (``{"bots": [...], "seed"}``)."""
        bots = body.get("bots")
        if not isinstance(bots, list) or not 1 <= len(bots) <= 2:
            raise _bad("bots must be a list of 1 or 2 bot names")
        seed = _parse_seed(body.get("seed"))
        names = [_check_bot(b, seed) for b in bots]
        with self._lock:
            session = _GamesSession(names, seed)
            sid = self._add(session)
            return {
                "id": sid,
                "seed": seed,
                "games": [
                    {"bot": s.bot_name, "initial_board": s.initial_board}
                    for s in session.steppers
                ],
            }

    def step(self, sid: str, body: dict) -> dict:
        """Advance every unfinished game by up to ``n`` shared moves.

        Returns ``steps`` (one list of entries per move, ``None`` for a
        finished game), ``done`` flags, and ``state`` (current board, score and
        max tile per game, so a client can show the position after the last
        entry).
        """
        n = body.get("n", 1)
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MAX_STEP:
            raise _bad(f"n must be an integer in 1..{MAX_STEP}")
        with self._lock:
            session = self._games(sid)
            steps: list[list[dict | None]] = []
            for _ in range(n):
                if all(s.done for s in session.steppers):
                    break
                steps.append([s.step() for s in session.steppers])
            return {
                "steps": steps,
                "done": [s.done for s in session.steppers],
                "state": [
                    {
                        "final_board": board_to_cells(s.game.board),
                        "final_score": s.game.score,
                        "max_tile": s.game.max_tile,
                    }
                    for s in session.steppers
                ],
            }

    def replay(self, sid: str) -> dict:
        """Return the schema-v1 replay of a bot-games session so far.

        Each game carries an extra ``complete`` flag (false while unfinished).
        """
        with self._lock:
            session = self._games(sid)
            games = []
            for s in session.steppers:
                g = s.to_game_dict()
                g["moves"] = list(g["moves"])
                g["complete"] = s.done
                games.append(g)
            return make_replay(games, session.seed)

    def new_human(self, body: dict) -> dict:
        """Start a human game (``{"seed": int|null, "advisor": name}``)."""
        seed = _parse_seed(body.get("seed"))
        advisor = _check_bot(body.get("advisor", DEFAULT_ADVISOR), seed)
        with self._lock:
            session = _HumanSession(seed, advisor)
            sid = self._add(session)
            return {
                "id": sid,
                "seed": seed,
                "initial_board": session.initial_board,
                "advisor": advisor,
            }

    def human_move(self, sid: str, body: dict) -> dict:
        """Play a human move; report the advisor's choice for the same board."""
        name = body.get("dir")
        if not isinstance(name, str) or name not in Direction.__members__:
            raise _bad("dir must be one of UP, DOWN, LEFT, RIGHT")
        direction = Direction[name]
        with self._lock:
            s = self._human(sid)
            # Illegal moves change nothing and do not consult the advisor.
            if move(s.game.board, direction)[0] == s.game.board:
                return {"moved": False, "done": s.game.done}
            advice, _ = s.hint()
            entry = apply_move(s.game, direction, 0.0)
            assert entry is not None  # legality was checked above
            s.entries.append(entry)
            agree = advice == name
            s.agree += agree
            return {
                "moved": True,
                "entry": entry,
                "done": s.game.done,
                "advice": advice,
                "agree": agree,
                "agreement": {"agree": s.agree, "total": len(s.entries)},
            }

    def hint(self, sid: str) -> dict:
        """Return the advisor's move for the current board of a human game."""
        with self._lock:
            direction, ms = self._human(sid).hint()
            return {"dir": direction, "ms": ms}

    def human_replay(self, sid: str) -> dict:
        """Return the schema-v1 replay of a human game so far."""
        with self._lock:
            s = self._human(sid)
            game = s.to_game_dict()
            game["moves"] = list(game["moves"])
            return make_replay([game], s.seed)


_GAMES_STEP = re.compile(r"^/api/games/([0-9a-f]+)/step$")
_GAMES_REPLAY = re.compile(r"^/api/games/([0-9a-f]+)/replay$")
_HUMAN_MOVE = re.compile(r"^/api/human/([0-9a-f]+)/move$")
_HUMAN_HINT = re.compile(r"^/api/human/([0-9a-f]+)/hint$")
_HUMAN_REPLAY = re.compile(r"^/api/human/([0-9a-f]+)/replay$")


class _Handler(BaseHTTPRequestHandler):
    """Routes HTTP requests to the server's :class:`LiveState`."""

    server: LiveServer

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """Silence the default request logging."""

    def _send(self, status: int, payload: bytes, ctype: str) -> None:
        """Write a complete response."""
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, status: int, obj: object) -> None:
        """Write a JSON response."""
        data = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        self._send(status, data, "application/json")

    def _read_body(self) -> dict:
        """Read and parse a JSON object body (empty body means ``{}``)."""
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError:
            raise _bad("invalid Content-Length") from None
        if length < 0:
            raise _bad("invalid Content-Length")
        if length > MAX_BODY_BYTES:
            raise ApiError(413, "request body too large")
        raw = self.rfile.read(length) if length else b""
        if not raw.strip():
            return {}
        try:
            body = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise _bad("body is not valid JSON") from None
        if not isinstance(body, dict):
            raise _bad("body must be a JSON object")
        return body

    def _dispatch(self, method: str) -> None:
        """Handle one request, mapping ApiError to a JSON error response."""
        path = self.path.split("?", 1)[0]
        state = self.server.state
        try:
            if method == "GET":
                if path in ("/", "/index.html"):
                    try:
                        page = VIEWER_PATH.read_bytes()
                    except OSError:
                        raise ApiError(404, "viewer page not found") from None
                    self._send(200, page, "text/html; charset=utf-8")
                    return
                if path == "/api/bots":
                    self._json(200, state.bots())
                    return
                if m := _GAMES_REPLAY.match(path):
                    self._json(200, state.replay(m.group(1)))
                    return
                if m := _HUMAN_HINT.match(path):
                    self._json(200, state.hint(m.group(1)))
                    return
                if m := _HUMAN_REPLAY.match(path):
                    self._json(200, state.human_replay(m.group(1)))
                    return
            else:
                if path == "/api/games":
                    self._json(200, state.new_games(self._read_body()))
                    return
                if m := _GAMES_STEP.match(path):
                    self._json(200, state.step(m.group(1), self._read_body()))
                    return
                if path == "/api/human":
                    self._json(200, state.new_human(self._read_body()))
                    return
                if m := _HUMAN_MOVE.match(path):
                    self._json(200, state.human_move(m.group(1), self._read_body()))
                    return
            raise ApiError(404, "not found")
        except ApiError as exc:
            self._json(exc.status, {"error": exc.message})

    def do_GET(self) -> None:  # noqa: N802
        """Handle GET requests."""
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        """Handle POST requests."""
        self._dispatch("POST")


class LiveServer(ThreadingHTTPServer):
    """A threading HTTP server that owns its :class:`LiveState`."""

    daemon_threads = True

    def __init__(self, address: tuple[str, int]) -> None:
        """Bind to ``address`` and create the session state."""
        super().__init__(address, _Handler)
        self.state = LiveState()


def make_server(host: str = "127.0.0.1", port: int = 8048) -> LiveServer:
    """Create (but do not start) a live server; ``port=0`` picks a free port."""
    return LiveServer((host, port))


def main(argv: list[str] | None = None) -> None:
    """Command-line entry point: serve until Ctrl+C."""
    parser = argparse.ArgumentParser(description="Live 2048 viewer server.")
    parser.add_argument("--port", type=int, default=8048)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    server = make_server(args.host, args.port)
    url = f"http://{args.host}:{server.server_address[1]}/"
    print(f"Serving live viewer at {url} (Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
