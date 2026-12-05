"""Phase 1 benchmark: bitboard engine vs list-based reference engine.

Run from the repo root:
    python experiments/engine_benchmark.py --label <run_label>

Rows are APPENDED to results/engine_benchmark.csv. engine_version is the short git
hash of the last commit touching the measured code (src/game for the bitboard engine,
tests/reference_board.py for the list reference), plus "-dirty" if it has uncommitted changes.
"""
import argparse
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pandas as pd

from src.game import Direction, Game, from_grid, to_grid, move, legal_moves, is_game_over
from tests.reference_board import ref_move, ref_legal_moves, ref_is_game_over

SEED = 20240601
N_BOARDS = 2000
N_GAMES = 40
REPEATS = 5
DIRS = list(Direction)


def collect_boards():
    rng = random.Random(SEED)
    games = []
    for g in range(N_GAMES):
        game = Game(seed=SEED + g)
        boards = []
        while not game.done:
            lm = legal_moves(game.board)
            game.step(rng.choice(lm))
            boards.append(game.board)
        games.append(boards)
    # sample evenly across games and game stages
    pool = [b for bs in games for b in bs]
    return random.Random(SEED).sample(pool, N_BOARDS)


def bench_ops(boards, grids):
    def bb_move():
        for b in boards:
            for d in DIRS:
                move(b, d)

    def bb_legal():
        for b in boards:
            legal_moves(b)

    def bb_over():
        for b in boards:
            is_game_over(b)

    def ref_move_all():
        for g in grids:
            for d in DIRS:
                ref_move(g, d)

    def ref_legal():
        for g in grids:
            ref_legal_moves(g)

    def ref_over():
        for g in grids:
            ref_is_game_over(g)

    n = len(boards)
    return {
        "bitboard": {"move": (bb_move, 4 * n), "legal_moves": (bb_legal, n), "is_game_over": (bb_over, n)},
        "list_reference": {"move": (ref_move_all, 4 * n), "legal_moves": (ref_legal, n), "is_game_over": (ref_over, n)},
    }


def import_cost():
    code = ("import time; t=time.perf_counter(); import src.game.board; "
            "print(time.perf_counter()-t)")
    vals = [float(subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True,
                                 text=True, check=True).stdout) for _ in range(5)]
    return vals


def engine_version(path):
    h = subprocess.run(["git", "log", "-1", "--format=%h", "--", path], cwd=ROOT,
                       capture_output=True, text=True, check=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", path], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.strip()
    return h + ("-dirty" if dirty else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True, help="run label stored in the run_label column")
    ap.add_argument("--out", default=None,
                    help="CSV to append to (default: results/engine_benchmark.csv under the repo root)")
    args = ap.parse_args()
    versions = {"bitboard": engine_version("src/game"),
                "list_reference": engine_version("tests/reference_board.py")}
    boards = collect_boards()
    grids = [to_grid(b) for b in boards]
    assert all(from_grid(g) == b for g, b in zip(grids, boards))
    ops = bench_ops(boards, grids)
    today = date.today().isoformat()
    rows = []
    for engine, d in ops.items():
        for op, (fn, n_calls) in d.items():
            fn()  # warm-up
            for rep in range(REPEATS):
                t0 = time.perf_counter()
                fn()
                dt = time.perf_counter() - t0
                rows.append(dict(date=today, engine=engine, operation=op, n_calls=n_calls,
                                 total_seconds=dt, calls_per_second=n_calls / dt,
                                 microseconds_per_call=dt / n_calls * 1e6, seed=SEED,
                                 python_version=platform.python_version(), platform=platform.platform(),
                                 engine_version=versions[engine], run_label=args.label))
    df = pd.DataFrame(rows)
    out = args.out or os.path.join(ROOT, "results", "engine_benchmark.csv")
    df.to_csv(out, mode="a", header=not os.path.exists(out), index=False)

    med = df.groupby(["operation", "engine"])["microseconds_per_call"].median().unstack()
    summ = pd.DataFrame({
        "bitboard_us": med["bitboard"], "list_ref_us": med["list_reference"],
        "bitboard_calls_per_s": 1e6 / med["bitboard"], "list_ref_calls_per_s": 1e6 / med["list_reference"],
        "speedup": med["list_reference"] / med["bitboard"]})
    print(f"seed={SEED} boards={len(boards)} repeats={REPEATS} python={platform.python_version()}")
    print(summ.round(2).to_string())
    iv = import_cost()
    print(f"import src.game.board (fresh subprocess, 5 runs): median {statistics.median(iv)*1000:.1f} ms, "
          f"min {min(iv)*1000:.1f} ms, max {max(iv)*1000:.1f} ms")
    print("wrote", out)


if __name__ == "__main__":
    main()
