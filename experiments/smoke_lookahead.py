"""Phase 4 smoke test: 10 games (seeds 0-9) each of random, corner, lookahead-1/2/3.

Run from the repo root:  python experiments/smoke_lookahead.py
Same game logic as src.bots.runner.play_game (Game(seed), bot via registry), but every
per-move time is kept so the p95 is real. Writes results/phase4_smoke_games.csv and
results/phase4_smoke_summary.csv.
"""
import os, platform, subprocess, sys, time
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np
import pandas as pd

from src.game import Game
from src.bots.registry import make_bot

SEEDS = range(10)
BOTS = ["random", "corner", "lookahead-1", "lookahead-2", "lookahead-3"]
TILES = (64, 128, 256, 512, 1024, 2048, 4096)


def play(name, seed):
    bot = make_bot(name, seed)
    game = Game(seed)
    times = []
    while not game.done:
        t0 = time.perf_counter(); d = bot.choose_move(game.board); times.append(time.perf_counter() - t0)
        if not game.step(d).moved:
            raise RuntimeError(f"illegal move {name} seed {seed}")
    return game, np.array(times) * 1000


def main():
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()
    meta = dict(date=date.today().isoformat(), python_version=platform.python_version(), git_commit=commit)
    rows, all_times = [], {n: [] for n in BOTS}
    for name in BOTS:
        for seed in SEEDS:
            g, t = play(name, seed)
            all_times[name].append(t)
            rows.append(dict(bot=name, seed=seed, score=g.score, max_tile=g.max_tile, moves=g.moves,
                             mean_ms_per_move=t.mean(), p95_ms_per_move=np.percentile(t, 95),
                             max_ms_per_move=t.max(), **meta))
            print(rows[-1], flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(ROOT, "results", "phase4_smoke_games.csv"), index=False)
    summ = []
    for name in BOTS:
        d = df[df.bot == name]; t = np.concatenate(all_times[name])
        row = dict(bot=name, games=len(d), mean_score=d.score.mean(), median_score=d.score.median(),
                   std_score=d.score.std(), max_score=d.score.max(), total_moves=len(t),
                   mean_ms_per_move=t.mean(), p95_ms_per_move=np.percentile(t, 95), max_ms_per_move=t.max())
        for tile in sorted(set(TILES) | set(d.max_tile.unique())):
            row[f"n_max_tile_{tile}"] = int((d.max_tile == tile).sum())
        row["n_reached_2048"] = int((d.max_tile >= 2048).sum())
        summ.append(row)
    s = pd.DataFrame(summ).fillna(0)
    for c in s.columns:
        if c.startswith("n_max_tile_"): s[c] = s[c].astype(int)
    for k, v in meta.items(): s[k] = v
    s.to_csv(os.path.join(ROOT, "results", "phase4_smoke_summary.csv"), index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 50)
    print(s.drop(columns=list(meta)).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
