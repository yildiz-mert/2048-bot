"""Phase 3 benchmark: heuristic evaluation and LookaheadBot(1).choose_move speed.

Run from the repo root:  python experiments/eval_benchmark.py
Boards come from seeded lookahead-1 games (positions sampled across game stages).
Writes results/eval_benchmark.csv (overwritten; one row per function and repeat).
"""
import os
import platform
import random
import sys
import time
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pandas as pd

from src.game import Game
from src.bots.heuristics import (DEFAULT_WEIGHTS, evaluate, empty_term, monotonicity_term,
                                 smoothness_term, corner_term)
from src.bots.lookahead_bot import LookaheadBot

SEED = 20240601
N_GAMES = 10
N_BOARDS = 2000
REPEATS = 5


def collect_boards():
    bot = LookaheadBot(1)
    pool = []
    for g in range(N_GAMES):
        game = Game(seed=SEED + g)
        while not game.done:
            pool.append(game.board)  # boards before each move: always has a legal move
            game.step(bot.choose_move(game.board))
    return random.Random(SEED).sample(pool, min(N_BOARDS, len(pool))), len(pool)


def main():
    boards, pool_size = collect_boards()
    bot = LookaheadBot(1)
    funcs = {
        "evaluate": lambda b: evaluate(b, DEFAULT_WEIGHTS),
        "empty_term": empty_term, "monotonicity_term": monotonicity_term,
        "smoothness_term": smoothness_term, "corner_term": corner_term,
        "LookaheadBot(1).choose_move": bot.choose_move,
    }
    rows = []
    today = date.today().isoformat()
    for name, f in funcs.items():
        def run():
            for b in boards:
                f(b)
        run()  # warm-up
        for rep in range(REPEATS):
            t0 = time.perf_counter()
            run()
            dt = time.perf_counter() - t0
            rows.append(dict(function=name, repeat=rep, n_boards=len(boards), repeats=REPEATS,
                             us_per_call=dt / len(boards) * 1e6, seed=SEED, pool_size=pool_size,
                             python_version=platform.python_version(), date=today))
    df = pd.DataFrame(rows)
    g = df.groupby("function", sort=False)["us_per_call"].median().rename("median_us_per_call")
    df = df.merge(g, on="function")
    df["calls_per_sec"] = 1e6 / df["median_us_per_call"]
    out = os.path.join(ROOT, "results", "eval_benchmark.csv")
    df.to_csv(out, index=False)
    s = df.groupby("function", sort=False)[["median_us_per_call", "calls_per_sec"]].first()
    print(f"seed={SEED} boards={len(boards)} (pool {pool_size}) repeats={REPEATS}")
    print(s.round(2).to_string())
    print("wrote", out)


if __name__ == "__main__":
    main()
