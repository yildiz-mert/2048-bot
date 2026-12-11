"""Phase 5: 100-game comparison of all bots (resumable).

Run from the repo root:
    source .venv/bin/activate
    caffeinate -i python experiments/phase5_compare.py

Outputs in --out-dir (default results/):
    phase5_games.csv         one row per finished game (appended + flushed)
    phase5_move_times.csv.gz raw per-move times, columns bot,seed,move,ms (NO header row)
                             (gzip members are appended per game; pandas reads
                             the concatenation transparently)
    phase5_summary.csv       per-bot summary, recomputed from the files on disk
    phase5_checks.csv        consistency checks

Fixed seeds: games use seeds 0-99 (the random bot seed equals the game seed);
the bootstrap uses BOOTSTRAP_SEED. Run on a quiet machine.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import platform
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from src.bots.registry import make_bot  # noqa: E402
from src.bots.runner import play_game  # noqa: E402

DEFAULT_BOTS = ["random", "corner", "lookahead-1", "lookahead-2", "lookahead-3"]
BOOTSTRAP_SEED = 20261211
N_BOOT = 10_000
MILESTONES = (512, 1024, 2048)
TILES = [2 ** k for k in range(3, 18)]  # histogram columns 8 .. 131072
GAMES_COLS = [
    "bot", "seed", "score", "max_tile", "moves",
    "mean_ms_per_move", "median_ms_per_move", "p95_ms_per_move",
    "max_ms_per_move", "n_moves_over_100ms",
    "move_to_512", "move_to_1024", "move_to_2048",
    "date", "python_version", "platform", "git_commit",
]


def parse_seeds(text: str) -> list[int]:
    seeds: list[int] = []
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            seeds.extend(range(int(a), int(b) + 1))
        else:
            seeds.append(int(part))
    return seeds


def git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO, text=True
        ).strip()
    except Exception:
        return "unknown"


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (float(centre - half), float(centre + half))


def bootstrap_ci_mean(x, n_boot: int = N_BOOT, seed: int = BOOTSTRAP_SEED):
    """95% percentile bootstrap CI of the mean."""
    x = np.asarray(x, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n_boot, len(x)))
    means = x[idx].mean(axis=1)
    return (float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))


def read_games(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=GAMES_COLS)
    return pd.read_csv(path)


def run_games(out: Path, bots: list[str], seeds: list[int]) -> None:
    games_path = out / "phase5_games.csv"
    times_path = out / "phase5_move_times.csv.gz"
    done = set()
    existing = read_games(games_path)
    for b, s in zip(existing["bot"], existing["seed"]):
        done.add((b, int(s)))
    new_file = not games_path.exists() or games_path.stat().st_size == 0
    commit = git_commit()
    t_start = time.time()
    with open(games_path, "a", newline="") as gf:
        writer = csv.writer(gf)
        if new_file:
            writer.writerow(GAMES_COLS)
            gf.flush()
        for bot_name in bots:
            for seed in seeds:
                if (bot_name, seed) in done:
                    continue
                rec = play_game(make_bot(bot_name, seed), seed, record_times=True)
                t = np.asarray(rec.move_times_ms, dtype=float)
                ftm = dict(rec.first_move_to_tile)
                # Move times first, then the games row: a crash in between
                # leaves orphan times that are ignored (no games row).
                lines = "".join(
                    f"{bot_name},{seed},{i},{v:.5f}\n" for i, v in enumerate(t, 1)
                )
                with gzip.open(times_path, "ab") as tf:
                    tf.write(lines.encode())
                writer.writerow([
                    bot_name, seed, rec.score, rec.max_tile, rec.moves,
                    float(t.mean()), float(np.median(t)),
                    float(np.percentile(t, 95)), float(t.max()),
                    int((t > 100).sum()),
                    ftm[512], ftm[1024], ftm[2048],
                    date.today().isoformat(), platform.python_version(),
                    platform.platform(), commit,
                ])
                gf.flush()
                print(
                    f"{bot_name} seed={seed} score={rec.score} max={rec.max_tile} "
                    f"moves={rec.moves} mean_ms={t.mean():.3f} "
                    f"elapsed={time.time() - t_start:.0f}s",
                    flush=True,
                )


def read_move_times(out: Path, games: pd.DataFrame) -> pd.DataFrame:
    path = out / "phase5_move_times.csv.gz"
    if not path.exists():
        return pd.DataFrame(columns=["bot", "seed", "move", "ms"])
    mt = pd.read_csv(path, names=["bot", "seed", "move", "ms"])
    mt = mt.drop_duplicates(["bot", "seed", "move"], keep="last")
    keys = set(zip(games["bot"], games["seed"]))
    mask = [(b, s) in keys for b, s in zip(mt["bot"], mt["seed"])]
    return mt[mask]


def summarize(out: Path, bots: list[str]) -> pd.DataFrame:
    games = read_games(out / "phase5_games.csv").drop_duplicates(
        ["bot", "seed"], keep="last"
    )
    mt = read_move_times(out, games)
    rows = []
    for bot in bots:
        g = games[games["bot"] == bot]
        if g.empty:
            continue
        n = len(g)
        m = mt[mt["bot"] == bot]["ms"].to_numpy()
        lo, hi = bootstrap_ci_mean(g["score"])
        k2048 = int((g["max_tile"] >= 2048).sum())
        wl, wh = wilson_ci(k2048, n)
        row = {
            "bot": bot,
            "games": n,
            "mean_score": g["score"].mean(),
            "median_score": g["score"].median(),
            "std_score": g["score"].std(ddof=1) if n > 1 else float("nan"),
            "score_ci95_low": lo,
            "score_ci95_high": hi,
            "reach_2048_rate": k2048 / n,
            "reach_2048_wilson_low": wl,
            "reach_2048_wilson_high": wh,
            "reach_1024_rate": (g["max_tile"] >= 1024).mean(),
            "reach_4096_rate": (g["max_tile"] >= 4096).mean(),
        }
        for tile in TILES:
            row[f"n_max_tile_{tile}"] = int((g["max_tile"] == tile).sum())
        row.update({
            "mean_ms_per_move": m.mean() if len(m) else float("nan"),
            "median_ms_per_move": np.median(m) if len(m) else float("nan"),
            "p95_ms_per_move": np.percentile(m, 95) if len(m) else float("nan"),
            "max_ms_per_move": m.max() if len(m) else float("nan"),
            "total_moves": int(g["moves"].sum()),
            "n_moves_over_100ms": int((m > 100).sum()),
            "median_move_to_2048": g["move_to_2048"].dropna().median()
            if g["move_to_2048"].notna().any() else float("nan"),
            "bootstrap_seed": BOOTSTRAP_SEED,
            "n_bootstrap": N_BOOT,
            "seeds": f"{g['seed'].min()}-{g['seed'].max()}",
            "date": date.today().isoformat(),
            "python_version": platform.python_version(),
            "git_commit": git_commit(),
        })
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(out / "phase5_summary.csv", index=False)
    return df


def run_checks(out: Path, bots: list[str], recheck_seeds: list[int]) -> pd.DataFrame:
    games = read_games(out / "phase5_games.csv")
    rows = []
    cols = ["score", "max_tile", "moves"]
    # (a) compare with Phase 4 smoke results, seeds 0-9
    smoke_path = REPO / "results" / "phase4_smoke_games.csv"
    smoke = pd.read_csv(smoke_path)
    smoke = smoke[smoke["seed"] <= 9]
    for _, s in smoke.iterrows():
        if s["bot"] not in bots:
            continue
        g = games[(games["bot"] == s["bot"]) & (games["seed"] == s["seed"])]
        if g.empty:
            continue
        ok = all(int(g.iloc[0][c]) == int(s[c]) for c in cols)
        rows.append({
            "check": "phase4_smoke_match", "bot": s["bot"], "seed": int(s["seed"]),
            "ok": ok,
            "detail": "; ".join(f"{c}: {int(g.iloc[0][c])} vs {int(s[c])}" for c in cols),
        })
    # (b) rerun lookahead-3 on a few seeds
    if "lookahead-3" in bots:
        for seed in recheck_seeds:
            g = games[(games["bot"] == "lookahead-3") & (games["seed"] == seed)]
            if g.empty:
                continue
            rec = play_game(make_bot("lookahead-3", seed), seed)
            new = {"score": rec.score, "max_tile": rec.max_tile, "moves": rec.moves}
            ok = all(int(g.iloc[0][c]) == new[c] for c in cols)
            rows.append({
                "check": "lookahead-3_rerun", "bot": "lookahead-3", "seed": seed,
                "ok": ok,
                "detail": "; ".join(f"{c}: {int(g.iloc[0][c])} vs {new[c]}" for c in cols),
            })
    df = pd.DataFrame(rows, columns=["check", "bot", "seed", "ok", "detail"])
    df.to_csv(out / "phase5_checks.csv", index=False)
    return df


def self_test_helpers() -> None:
    """Hand-computed checks of the Wilson and bootstrap helpers."""
    lo, hi = wilson_ci(7, 10)
    # Wilson 7/10, z=1.96: centre=(0.7+0.19208)/1.38416=0.64452,
    # half=1.96*sqrt(0.021+0.0096037)/1.38415=0.24773 -> [0.3968, 0.8922]
    assert abs(lo - 0.3968) < 5e-4 and abs(hi - 0.8922) < 5e-4, (lo, hi)
    blo, bhi = bootstrap_ci_mean([5.0] * 20)
    assert blo == bhi == 5.0
    blo, bhi = bootstrap_ci_mean(np.arange(100))
    assert 43 < blo < 45 and 54 < bhi < 56.5, (blo, bhi)  # 49.5 +- 1.96*2.89
    assert bootstrap_ci_mean(np.arange(100)) == (blo, bhi)  # reproducible
    print(f"helpers OK: wilson(7,10)=({lo:.4f},{hi:.4f}) boot(0..99)=({blo:.2f},{bhi:.2f})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out-dir", default=str(REPO / "results"))
    ap.add_argument("--seeds", default="0-99")
    ap.add_argument("--bots", default=",".join(DEFAULT_BOTS))
    ap.add_argument("--summary-only", action="store_true")
    ap.add_argument("--skip-checks", action="store_true")
    ap.add_argument("--recheck-seeds", default="0,1,2",
                    help="seeds for the lookahead-3 rerun check")
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    bots = args.bots.split(",")
    seeds = parse_seeds(args.seeds)
    self_test_helpers()

    if not args.summary_only:
        run_games(out, bots, seeds)
    summary = summarize(out, bots)
    with pd.option_context("display.width", 200, "display.max_columns", 50):
        print(summary[["bot", "games", "mean_score", "median_score",
                       "reach_2048_rate", "reach_4096_rate", "mean_ms_per_move",
                       "p95_ms_per_move", "max_ms_per_move",
                       "n_moves_over_100ms"]].to_string(index=False))
    if not args.skip_checks and not args.summary_only:
        checks = run_checks(out, bots, parse_seeds(args.recheck_seeds))
        print(checks.to_string(index=False))
        print("ALL CHECKS OK" if checks["ok"].all() else "CHECK FAILURES")


if __name__ == "__main__":
    main()
