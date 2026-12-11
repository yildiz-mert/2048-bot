"""Phase 4 timing: LookaheadBot(d).choose_move for d = 1..4 on a fixed seeded board pool.

Run from the repo root:  python experiments/lookahead_timing.py
Pool: boards before each move in lookahead-2 games (game seeds POOL_SEEDS), sampled per
empty-cell bucket with random.Random(SAMPLE_SEED). Depth 1-3 use up to N_PER_BUCKET boards per
bucket; depth 4 uses the first N4_PER_BUCKET of those. use_tt=True and use_tt=False are timed
back to back (all boards TT on, then all boards TT off) for depths 2 and 3.
Writes results/lookahead_timing.csv.
"""
import os, platform, random, subprocess, sys, time
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np
import pandas as pd

from src.game import Game, count_empty
from src.bots.lookahead_bot import LookaheadBot

POOL_SEEDS = list(range(100, 110))
SAMPLE_SEED = 12345
N_PER_BUCKET = 50
N4_PER_BUCKET = 8
BUCKETS = {"0-3": (0, 3), "4-7": (4, 7), "8-11": (8, 11), "12-15": (12, 15)}


def bucket_of(b):
    e = count_empty(b)
    for name, (lo, hi) in BUCKETS.items():
        if lo <= e <= hi:
            return name


def collect_pool():
    bot = LookaheadBot(2)
    pool = {k: [] for k in BUCKETS}
    for s in POOL_SEEDS:
        g = Game(seed=s)
        while not g.done:
            pool[bucket_of(g.board)].append(g.board)
            g.step(bot.choose_move(g.board))
    sizes = {k: len(v) for k, v in pool.items()}
    rng = random.Random(SAMPLE_SEED)
    chosen = {k: rng.sample(v, min(N_PER_BUCKET, len(v))) for k, v in pool.items()}
    return chosen, sizes


def time_boards(bot, boards):
    bot.choose_move(boards[0])  # warm-up
    out = []
    for b in boards:
        t0 = time.perf_counter(); bot.choose_move(b); out.append((time.perf_counter() - t0) * 1000)
    return out


def main():
    chosen, sizes = collect_pool()
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()
    meta = dict(pool_seeds=f"{POOL_SEEDS[0]}-{POOL_SEEDS[-1]}", sample_seed=SAMPLE_SEED,
                date=date.today().isoformat(), python_version=platform.python_version(),
                platform=platform.platform(), git_commit=commit)
    print("pool sizes", sizes, "chosen", {k: len(v) for k, v in chosen.items()})
    configs = [(1, True), (2, True), (2, False), (3, True), (3, False), (4, True)]
    rows = []
    for depth, tt in configs:
        per = {}
        for k, bs in chosen.items():
            use = bs[:N4_PER_BUCKET] if depth == 4 else bs
            per[k] = time_boards(LookaheadBot(depth, use_tt=tt), use)
            print(f"d={depth} tt={tt} {k} n={len(use)} mean={np.mean(per[k]):.3f} ms", flush=True)
        per["all"] = [x for k in BUCKETS for x in per[k]]
        for k, v in per.items():
            a = np.array(v)
            rows.append(dict(depth=depth, use_tt=tt, bucket=k, n_boards=len(a), mean_ms=a.mean(),
                             median_ms=np.median(a), p95_ms=np.percentile(a, 95), max_ms=a.max(),
                             **meta))
    df = pd.DataFrame(rows)
    out = os.path.join(ROOT, "results", "lookahead_timing.csv")
    df.to_csv(out, index=False)
    pd.set_option("display.width", 200)
    print(df[["depth", "use_tt", "bucket", "n_boards", "mean_ms", "median_ms", "p95_ms", "max_ms"]]
          .round(3).to_string(index=False))
    print("wrote", out)


if __name__ == "__main__":
    main()
