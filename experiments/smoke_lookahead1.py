"""Phase 3 smoke test: 10 games (seeds 0-9) each of random, corner, lookahead-1.

Run from the repo root:  python experiments/smoke_lookahead1.py
Only a smoke test; the full 100-game runs are Phase 5.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pandas as pd

from src.bots.registry import make_bot
from src.bots.runner import play_game

SEEDS = range(10)
BOTS = ["random", "corner", "lookahead-1"]


def main():
    rows = []
    for name in BOTS:
        for seed in SEEDS:
            r = play_game(make_bot(name, seed), seed)
            rows.append(dict(bot=name, seed=seed, score=r.score, max_tile=r.max_tile, moves=r.moves,
                             mean_ms_per_move=r.mean_move_time_ms, max_ms_per_move=r.max_move_time_ms))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(ROOT, "results", "phase3_smoke_games.csv"), index=False)
    summ = []
    for name in BOTS:
        d = df[df.bot == name]
        row = dict(bot=name, games=len(d), mean_score=d.score.mean(), median_score=d.score.median(),
                   std_score=d.score.std(), max_score=d.score.max(),
                   mean_ms_per_move=d.mean_ms_per_move.mean(), max_ms_per_move=d.max_ms_per_move.max())
        for t in (256, 512, 1024, 2048, 4096):
            row[f"n_max_tile_{t}"] = int((d.max_tile == t).sum())
        row["n_reached_2048"] = int((d.max_tile >= 2048).sum())
        summ.append(row)
    s = pd.DataFrame(summ)
    s.to_csv(os.path.join(ROOT, "results", "phase3_smoke_summary.csv"), index=False)
    pd.set_option("display.width", 250)
    print(s.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
