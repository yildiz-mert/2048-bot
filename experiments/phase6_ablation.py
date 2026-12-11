"""Phase 6: heuristic ablation and depth comparison (resumable).

Run from the repo root (always under caffeinate):
    source .venv/bin/activate
    # outcome runs, one process per tag, each with its own part file
    caffeinate -i python experiments/phase6_ablation.py run --tag d3-no-corner \
        --job 3:no-corner:0-99
    # timing run (sequential, quiet machine, after all outcome runs)
    caffeinate -i python experiments/phase6_ablation.py timing
    # merge, statistics, checks, T1 corner agreement, corner verdict
    caffeinate -i python experiments/phase6_ablation.py summarize

Job spec for --job: DEPTH:VARIANT[,VARIANT...]:SEEDS (e.g. 2:full,no-corner:100-499).
Each `run` process appends to results/phase6_parts/games_<tag>.csv (own file, no
concurrent appends). With --boards the board before each move is also written to
results/phase6_parts/boards_<tag>.csv.gz (columns seed,move,hex; no header).

Fixed seeds: game seeds as in the job specs; bootstrap seed 20261211 (10,000
resamples); T1 board-pool sample seed 6 (random.Random(6)).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import math
import platform
import random
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments"))

from src.bots.heuristics import corner_term  # noqa: E402
from src.bots.registry import make_bot  # noqa: E402
from src.bots.runner import play_game  # noqa: E402
from src.game import count_empty, is_game_over, legal_moves, move  # noqa: E402
from phase6_stats import holm, mcnemar_exact, paired_bootstrap_ci  # noqa: E402

RES = REPO / "results"
PARTS = RES / "phase6_parts"
BOOTSTRAP_SEED = 20261211
N_BOOT = 10_000
POOL_SEED = 6
POOL_N = 5000
TILES = [2 ** k for k in range(3, 18)]
LOO = ["no-empty", "no-mono", "no-smooth", "no-corner"]
GAMES_COLS = [
    "bot", "depth", "variant", "seed", "score", "max_tile", "moves",
    "mean_ms_per_move", "median_ms_per_move", "p95_ms_per_move",
    "max_ms_per_move", "n_moves_over_100ms",
    "move_to_512", "move_to_1024", "move_to_2048",
    "timing_comparable", "date", "python_version", "platform", "git_commit",
]


# ----------------------------------------------------------------- helpers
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
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (centre - half, centre + half)


def bootstrap_ci_mean(x, n_boot: int = N_BOOT, seed: int = BOOTSTRAP_SEED):
    x = np.asarray(x, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n_boot, len(x)))
    means = x[idx].mean(axis=1)
    return (float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))


def bot_name(depth: int, variant: str) -> str:
    return f"lookahead-{depth}:{variant}"


def read_done(path: Path) -> set[tuple[str, int]]:
    if not path.exists() or path.stat().st_size == 0:
        return set()
    df = pd.read_csv(path)
    return {(b, int(s)) for b, s in zip(df["bot"], df["seed"])}


# -------------------------------------------------------------------- run
def cmd_run(args) -> None:
    PARTS.mkdir(parents=True, exist_ok=True)
    games_path = PARTS / f"games_{args.tag}.csv"
    boards_path = PARTS / f"boards_{args.tag}.csv.gz"
    done = read_done(games_path)
    new_file = not games_path.exists() or games_path.stat().st_size == 0
    commit = git_commit()
    comparable = bool(args.timing_comparable)
    t0 = time.time()
    with open(games_path, "a", newline="") as gf:
        w = csv.writer(gf)
        if new_file:
            w.writerow(GAMES_COLS)
            gf.flush()
        for spec in args.job:
            d_text, v_text, s_text = spec.split(":")
            depth = int(d_text)
            for variant in v_text.split(","):
                name = bot_name(depth, variant)
                for seed in parse_seeds(s_text):
                    if (name, seed) in done:
                        continue
                    rec = play_game(
                        make_bot(name, seed), seed,
                        record_times=True, record_boards=args.boards,
                    )
                    if args.boards:
                        # boards first, games row last: orphan boards are deduped
                        lines = "".join(
                            f"{seed},{i},{b:016x}\n"
                            for i, b in enumerate(rec.boards, 1)
                        )
                        with gzip.open(boards_path, "ab") as bf:
                            bf.write(lines.encode())
                    t = np.asarray(rec.move_times_ms, dtype=float)
                    ftm = dict(rec.first_move_to_tile)
                    w.writerow([
                        name, depth, variant, seed, rec.score, rec.max_tile,
                        rec.moves, float(t.mean()), float(np.median(t)),
                        float(np.percentile(t, 95)), float(t.max()),
                        int((t > 100).sum()), ftm[512], ftm[1024], ftm[2048],
                        comparable, date.today().isoformat(),
                        platform.python_version(), platform.platform(), commit,
                    ])
                    gf.flush()
                    done.add((name, seed))
                    print(
                        f"{name} seed={seed} score={rec.score} max={rec.max_tile} "
                        f"moves={rec.moves} mean_ms={t.mean():.2f} "
                        f"elapsed={time.time() - t0:.0f}s", flush=True,
                    )


# ----------------------------------------------------------------- timing
TIMING_VARIANTS = ["full", "no-empty", "no-mono", "no-smooth", "no-corner"]


def cmd_timing(args) -> None:
    games_path = RES / "phase6_timing_games.csv"
    times_path = RES / "phase6_timing_move_times.csv.gz"
    done = read_done(games_path)
    new_file = not games_path.exists() or games_path.stat().st_size == 0
    commit = git_commit()
    t0 = time.time()
    with open(games_path, "a", newline="") as gf:
        w = csv.writer(gf)
        if new_file:
            w.writerow(GAMES_COLS)
            gf.flush()
        for variant in TIMING_VARIANTS:
            name = bot_name(3, variant)
            for seed in parse_seeds(args.seeds):
                if (name, seed) in done:
                    continue
                rec = play_game(make_bot(name, seed), seed, record_times=True)
                t = np.asarray(rec.move_times_ms, dtype=float)
                ftm = dict(rec.first_move_to_tile)
                lines = "".join(
                    f"{name},{seed},{i},{v:.5f}\n" for i, v in enumerate(t, 1)
                )
                with gzip.open(times_path, "ab") as tf:
                    tf.write(lines.encode())
                w.writerow([
                    name, 3, variant, seed, rec.score, rec.max_tile, rec.moves,
                    float(t.mean()), float(np.median(t)),
                    float(np.percentile(t, 95)), float(t.max()),
                    int((t > 100).sum()), ftm[512], ftm[1024], ftm[2048],
                    True, date.today().isoformat(), platform.python_version(),
                    platform.platform(), commit,
                ])
                gf.flush()
                print(f"{name} seed={seed} score={rec.score} max={rec.max_tile} "
                      f"moves={rec.moves} mean_ms={t.mean():.2f} "
                      f"elapsed={time.time() - t0:.0f}s", flush=True)
    write_timing_summary()


def write_timing_summary() -> pd.DataFrame:
    games = pd.read_csv(RES / "phase6_timing_games.csv").drop_duplicates(
        ["bot", "seed"], keep="last")
    mt = pd.read_csv(RES / "phase6_timing_move_times.csv.gz",
                     names=["bot", "seed", "move", "ms"])
    mt = mt.drop_duplicates(["bot", "seed", "move"], keep="last")
    rows = []
    for variant in TIMING_VARIANTS:
        name = bot_name(3, variant)
        g = games[games["bot"] == name]
        if g.empty:
            continue
        m = mt[(mt["bot"] == name) & mt["seed"].isin(g["seed"])]["ms"].to_numpy()
        rows.append({
            "bot": name, "depth": 3, "variant": variant, "games": len(g),
            "seeds": f"{g['seed'].min()}-{g['seed'].max()}",
            "total_moves": int(g["moves"].sum()),
            "mean_ms_per_move": m.mean(), "median_ms_per_move": np.median(m),
            "p95_ms_per_move": np.percentile(m, 95), "max_ms_per_move": m.max(),
            "n_moves_over_100ms": int((m > 100).sum()),
            "n_reach_2048": int((g["max_tile"] >= 2048).sum()),
            "mean_score": g["score"].mean(),
            "date": date.today().isoformat(),
            "python_version": platform.python_version(),
            "platform": platform.platform(), "git_commit": git_commit(),
        })
    df = pd.DataFrame(rows)
    df.to_csv(RES / "phase6_timing.csv", index=False)
    return df


# ------------------------------------------------------------- merge data
def load_merged() -> pd.DataFrame:
    parts = sorted(PARTS.glob("games_*.csv"))
    frames = [pd.read_csv(p) for p in parts if p.stat().st_size > 0]
    g = pd.concat(frames, ignore_index=True)
    g = g.drop_duplicates(["bot", "seed"], keep="last")
    g["source"] = "phase6"
    # Phase 5 rows for depth 3 full seeds 20-99
    p5 = pd.read_csv(RES / "phase5_games.csv")
    p5 = p5[(p5["bot"] == "lookahead-3") & (p5["seed"] >= 20) & (p5["seed"] <= 99)].copy()
    p5["bot"] = "lookahead-3:full"
    p5["depth"] = 3
    p5["variant"] = "full"
    p5["timing_comparable"] = True
    p5["source"] = "phase5"
    p5 = p5[g.columns]
    p5 = p5[~p5.set_index(["bot", "seed"]).index.isin(
        g.set_index(["bot", "seed"]).index)]
    merged = pd.concat([g, p5], ignore_index=True)
    return merged.sort_values(["depth", "variant", "seed"]).reset_index(drop=True)


def sel(games: pd.DataFrame, depth: int, variant: str, seeds: list[int]) -> pd.DataFrame:
    g = games[(games["depth"] == depth) & (games["variant"] == variant)]
    g = g[g["seed"].isin(seeds)].sort_values("seed")
    return g


# ---------------------------------------------------------------- summary
def summary_rows(games: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (depth, variant), g_all in games.groupby(["depth", "variant"]):
        ranges = [("0-99", range(0, 100))]
        if g_all["seed"].max() >= 100:
            ranges.append(("0-499", range(0, 500)))
        for label, rng in ranges:
            g = g_all[g_all["seed"].isin(list(rng))]
            n = len(g)
            if n == 0:
                continue
            lo, hi = bootstrap_ci_mean(g["score"])
            k = int((g["max_tile"] >= 2048).sum())
            wl, wh = wilson_ci(k, n)
            moves = g["moves"].to_numpy()
            row = {
                "bot": bot_name(depth, variant), "depth": depth,
                "variant": variant, "seed_range": label, "games": n,
                "n_phase5_rows": int((g["source"] == "phase5").sum()),
                "mean_score": g["score"].mean(),
                "median_score": g["score"].median(),
                "std_score": g["score"].std(ddof=1) if n > 1 else float("nan"),
                "score_ci95_low": lo, "score_ci95_high": hi,
                "reach_2048_n": k, "reach_2048_rate": k / n,
                "reach_2048_wilson_low": wl, "reach_2048_wilson_high": wh,
                "reach_1024_rate": (g["max_tile"] >= 1024).mean(),
                "reach_4096_rate": (g["max_tile"] >= 4096).mean(),
            }
            for tile in TILES:
                row[f"n_max_tile_{tile}"] = int((g["max_tile"] == tile).sum())
            row.update({
                "total_moves": int(moves.sum()),
                "ms_mean_move_weighted": float(
                    (g["mean_ms_per_move"] * g["moves"]).sum() / moves.sum()),
                "ms_median_of_game_medians": float(g["median_ms_per_move"].median()),
                "ms_p95_mean_of_game_p95": float(g["p95_ms_per_move"].mean()),
                "ms_max": float(g["max_ms_per_move"].max()),
                "n_moves_over_100ms": int(g["n_moves_over_100ms"].sum()),
                "timing_comparable": bool(g["timing_comparable"].astype(bool).all()),
                "median_move_to_2048": g["move_to_2048"].median()
                if g["move_to_2048"].notna().any() else float("nan"),
                "bootstrap_seed": BOOTSTRAP_SEED, "n_bootstrap": N_BOOT,
                "date": date.today().isoformat(),
                "python_version": platform.python_version(),
                "git_commit": git_commit(),
            })
            rows.append(row)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------- paired
def paired_row(games, cid, group, dA, vA, dB, vB, seeds, primary_corner=False,
               loo=False) -> dict:
    a = sel(games, dA, vA, seeds)
    b = sel(games, dB, vB, seeds)
    common = sorted(set(a["seed"]) & set(b["seed"]))
    if len(common) != len(seeds):
        raise RuntimeError(f"{cid}: only {len(common)} of {len(seeds)} paired seeds")
    a = a.set_index("seed").loc[common]
    b = b.set_index("seed").loc[common]
    diffs = (a["score"] - b["score"]).to_numpy()
    mean, lo, hi = paired_bootstrap_ci(diffs, N_BOOT, BOOTSTRAP_SEED)
    ra = (a["max_tile"] >= 2048).to_numpy()
    rb = (b["max_tile"] >= 2048).to_numpy()
    nb = int((ra & ~rb).sum())
    nc = int((~ra & rb).sum())
    return {
        "comparison": cid, "group": group,
        "bot_A": bot_name(dA, vA), "bot_B": bot_name(dB, vB),
        "seeds": f"{min(seeds)}-{max(seeds)}", "n": len(common),
        "mean_score_A": a["score"].mean(), "mean_score_B": b["score"].mean(),
        "mean_diff_A_minus_B": mean, "diff_ci95_low": lo, "diff_ci95_high": hi,
        "diff_ci_contains_0": bool(lo <= 0 <= hi),
        "reach_2048_A": int(ra.sum()), "reach_2048_B": int(rb.sum()),
        "discordant_b_A_only": nb, "discordant_c_B_only": nc,
        "mcnemar_p": mcnemar_exact(nb, nc), "holm_p": float("nan"),
        "in_holm_family": loo, "primary_corner_test": primary_corner,
        "bootstrap_seed": BOOTSTRAP_SEED, "n_bootstrap": N_BOOT,
    }


def build_paired(games: pd.DataFrame) -> pd.DataFrame:
    s100 = list(range(100))
    s500 = list(range(500))
    rows = []
    for d in (1, 2, 3):
        for x in LOO:
            rows.append(paired_row(
                games, f"d{d}:full-vs-{x}", "leave-one-out", d, "full", d, x,
                s100, primary_corner=(x == "no-corner"), loo=True))
    rows.append(paired_row(
        games, "d2:full-vs-no-corner@500", "corner-primary;corner-sweep",
        2, "full", 2, "no-corner", s500, primary_corner=True))
    for d in (1, 2):
        rows.append(paired_row(
            games, f"d{d}:only-mono-corner-vs-only-mono", "T3-overlap",
            d, "only-mono-corner", d, "only-mono", s100))
        rows.append(paired_row(
            games, f"d{d}:no-mono-vs-no-mono-corner", "T3-counter",
            d, "no-mono", d, "no-mono-corner", s100))
    for v in ("corner-20000", "corner-200000"):
        rows.append(paired_row(
            games, f"d2:full-vs-{v}@500", "corner-sweep", 2, "full", 2, v, s500))
    df = pd.DataFrame(rows)
    fam = df.index[df["in_holm_family"]].tolist()
    assert len(fam) == 12
    adj = holm(df.loc[fam, "mcnemar_p"].tolist())
    for i, p in zip(fam, adj):
        df.loc[i, "holm_p"] = p
    return df


def build_sweep(games: pd.DataFrame) -> pd.DataFrame:
    s500 = list(range(500))
    rows = []
    for w, v in [(0, "no-corner"), (2000, "full"), (20000, "corner-20000"),
                 (200000, "corner-200000")]:
        g = sel(games, 2, v, s500)
        n = len(g)
        lo, hi = bootstrap_ci_mean(g["score"])
        k = int((g["max_tile"] >= 2048).sum())
        wl, wh = wilson_ci(k, n)
        rows.append({
            "corner_weight": w, "bot": bot_name(2, v), "games": n, "seeds": "0-499",
            "mean_score": g["score"].mean(), "median_score": g["score"].median(),
            "std_score": g["score"].std(ddof=1),
            "score_ci95_low": lo, "score_ci95_high": hi,
            "reach_2048_n": k, "reach_2048_rate": k / n,
            "reach_2048_wilson_low": wl, "reach_2048_wilson_high": wh,
            "reach_1024_rate": (g["max_tile"] >= 1024).mean(),
            "reach_4096_rate": (g["max_tile"] >= 4096).mean(),
            "mean_moves": g["moves"].mean(),
            "ms_mean_move_weighted": float(
                (g["mean_ms_per_move"] * g["moves"]).sum() / g["moves"].sum()),
            "timing_comparable": bool(g["timing_comparable"].astype(bool).all()),
        })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------- T1
def load_board_pool() -> list[tuple[int, int, int]]:
    frames = []
    for p in sorted(PARTS.glob("boards_*.csv.gz")):
        frames.append(pd.read_csv(p, names=["seed", "move", "hex"], dtype=str))
    df = pd.concat(frames, ignore_index=True)
    df = df.drop_duplicates(["seed", "move"], keep="last")
    df["seed"] = df["seed"].astype(int)
    df["move"] = df["move"].astype(int)
    df = df.sort_values(["seed", "move"]).reset_index(drop=True)
    return [(int(s), int(m), int(h, 16))
            for s, m, h in zip(df["seed"], df["move"], df["hex"])]


def build_board_pool_file(pool) -> None:
    df = pd.DataFrame(pool, columns=["seed", "move", "board"])
    df["board"] = df["board"].map(lambda b: f"{b:016x}")
    df.to_csv(RES / "phase6_board_pool.csv.gz", index=False)


def empties_bucket(n: int) -> str:
    return "0-2" if n <= 2 else ("3-5" if n <= 5 else "6+")


def build_agreement(pool) -> tuple[pd.DataFrame, dict]:
    rng = random.Random(POOL_SEED)
    sample = rng.sample(pool, POOL_N)
    sample = [s for s in sample if not is_game_over(s[2])]
    n = len(sample)
    rows = []
    disagree_rows = []
    info = {}
    for depth in (1, 2, 3):
        full = make_bot(bot_name(depth, "full"))
        noc = make_bot(bot_name(depth, "no-corner"))
        by_bucket: dict[str, list[int]] = {"0-2": [0, 0], "3-5": [0, 0], "6+": [0, 0]}
        dis = 0
        for seed, mv, board in sample:
            a = full.choose_move(board)
            b = noc.choose_move(board)
            bk = by_bucket[empties_bucket(count_empty(board))]
            bk[1] += 1
            if a != b:
                dis += 1
                bk[0] += 1
                disagree_rows.append({
                    "depth": depth, "seed": seed, "move": mv,
                    "board": f"{board:016x}", "full_move": int(a),
                    "no_corner_move": int(b)})
        lo, hi = wilson_ci(dis, n)
        rows.append({
            "metric": "move_disagreement", "depth": depth, "bucket": "all",
            "k": dis, "n": n, "rate": dis / n, "wilson_low": lo, "wilson_high": hi,
            "agreement": 1 - dis / n, "pool_size": len(pool), "sample_seed": POOL_SEED,
            "sample_n_requested": POOL_N})
        info[depth] = {"agreement": 1 - dis / n, "disagree": dis, "n": n}
        for bkt, (k, m) in by_bucket.items():
            l2, h2 = wilson_ci(k, m)
            rows.append({
                "metric": "move_disagreement", "depth": depth, "bucket": f"empty {bkt}",
                "k": k, "n": m, "rate": k / m if m else float("nan"),
                "wilson_low": l2, "wilson_high": h2,
                "agreement": 1 - k / m if m else float("nan"),
                "pool_size": len(pool), "sample_seed": POOL_SEED,
                "sample_n_requested": POOL_N})
    # depth-1 corner_term variation among legal root children
    differs = 0
    chosen1 = 0
    full1 = make_bot(bot_name(1, "full"))
    for seed, mv, board in sample:
        vals = [corner_term(move(board, d)[0]) for d in legal_moves(board)]
        if len(set(vals)) > 1:
            differs += 1
        ch = full1.choose_move(board)
        if corner_term(move(board, ch)[0]) == 1:
            chosen1 += 1
    for metric, k in (("corner_term_differs_among_children", differs),
                      ("full_chosen_child_corner_term_is_1", chosen1)):
        lo, hi = wilson_ci(k, n)
        rows.append({"metric": metric, "depth": 1, "bucket": "all", "k": k, "n": n,
                     "rate": k / n, "wilson_low": lo, "wilson_high": hi,
                     "agreement": float("nan"), "pool_size": len(pool),
                     "sample_seed": POOL_SEED, "sample_n_requested": POOL_N})
    pd.DataFrame(disagree_rows).to_csv(RES / "phase6_corner_disagreements.csv",
                                       index=False)
    return pd.DataFrame(rows), info


# ----------------------------------------------------------------- checks
def build_checks(games: pd.DataFrame) -> pd.DataFrame:
    cols = ["score", "max_tile", "moves"]
    rows = []

    def add(check, bot, seed, ok, detail):
        rows.append({"check": check, "bot": bot, "seed": seed, "ok": bool(ok),
                     "detail": detail})

    def cmp(a, b):
        return all(int(a[c]) == int(b[c]) for c in cols), "; ".join(
            f"{c}: {int(a[c])} vs {int(b[c])}" for c in cols)

    # completeness
    expected = []
    for d in (1, 2):
        for v in ["full", "no-empty", "no-mono", "no-smooth", "no-corner",
                  "only-mono", "only-mono-corner", "no-mono-corner"]:
            expected += [(bot_name(d, v), s) for s in range(100)]
    for v in ["full", "no-corner", "corner-20000", "corner-200000"]:
        expected += [(bot_name(2, v), s) for s in range(500)]
    for v in LOO:
        expected += [(bot_name(3, v), s) for s in range(100)]
    expected += [(bot_name(3, "full"), s) for s in range(100)]
    have = set(zip(games["bot"], games["seed"]))
    missing = sorted(set(expected) - have)
    add("completeness", "all", "", not missing,
        f"{len(set(expected))} expected pairs, {len(missing)} missing")

    # Phase 5 match
    p5 = pd.read_csv(RES / "phase5_games.csv")
    p5i = p5.set_index(["bot", "seed"])
    gi = games.set_index(["bot", "seed"])
    for d, seeds in ((1, range(100)), (2, range(100)), (3, range(20))):
        for s in seeds:
            a = gi.loc[(bot_name(d, "full"), s)]
            b = p5i.loc[(f"lookahead-{d}", s)]
            ok, det = cmp(a, b)
            add("phase5_match", bot_name(d, "full"), s, ok, det)

    # reruns of seeds 0,1,2 for each ablation variant at depths 1-2
    variants = {1: ["full", "no-empty", "no-mono", "no-smooth", "no-corner",
                    "only-mono", "only-mono-corner", "no-mono-corner"],
                2: ["full", "no-empty", "no-mono", "no-smooth", "no-corner",
                    "only-mono", "only-mono-corner", "no-mono-corner",
                    "corner-20000", "corner-200000"]}
    for d, vs in variants.items():
        for v in vs:
            for s in (0, 1, 2):
                name = bot_name(d, v)
                rec = play_game(make_bot(name, s), s)
                new = {"score": rec.score, "max_tile": rec.max_tile, "moves": rec.moves}
                ok, det = cmp(gi.loc[(name, s)], new)
                add("rerun_identical", name, s, ok, det)

    # timing run E vs run C / D (depth 3, seeds 0-9)
    tg = pd.read_csv(RES / "phase6_timing_games.csv").drop_duplicates(
        ["bot", "seed"], keep="last")
    tgi = tg.set_index(["bot", "seed"])
    for v in TIMING_VARIANTS:
        for s in range(10):
            name = bot_name(3, v)
            ok, det = cmp(tgi.loc[(name, s)], gi.loc[(name, s)])
            add("timing_run_matches_outcome_run" if s > 2 else
                "rerun_identical_via_timing_run", name, s, ok, det)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- verdict
def build_verdict(paired: pd.DataFrame, agree_info: dict) -> pd.DataFrame:
    rows = []
    for d in (1, 2, 3):
        a = agree_info[d]["agreement"]
        rows.append({"criterion": f"agreement>=99% at depth {d}", "ok": a >= 0.99,
                     "detail": f"agreement={a:.4f} ({agree_info[d]['disagree']}"
                               f"/{agree_info[d]['n']} boards disagree)"})
    t2 = paired[paired["primary_corner_test"]]
    for _, r in t2.iterrows():
        rows.append({
            "criterion": f"McNemar p>=0.05 [{r['comparison']}]",
            "ok": r["mcnemar_p"] >= 0.05,
            "detail": f"b={r['discordant_b_A_only']} c={r['discordant_c_B_only']} "
                      f"p={r['mcnemar_p']:.4g} reach A={r['reach_2048_A']} "
                      f"B={r['reach_2048_B']}"})
    for _, r in t2.iterrows():
        rows.append({
            "criterion": f"paired score CI contains 0 [{r['comparison']}]",
            "ok": bool(r["diff_ci_contains_0"]),
            "detail": f"diff={r['mean_diff_A_minus_B']:.1f} "
                      f"CI=[{r['diff_ci95_low']:.1f}, {r['diff_ci95_high']:.1f}]"})
    useful = bool(((t2["mcnemar_p"] < 0.05) &
                   (t2["discordant_b_A_only"] > t2["discordant_c_B_only"])).any()
                  or (t2["diff_ci95_low"] > 0).any())
    harmful = bool(((t2["mcnemar_p"] < 0.05) &
                    (t2["discordant_b_A_only"] < t2["discordant_c_B_only"])).any()
                   or (t2["diff_ci95_high"] < 0).any())
    all_ok = all(r["ok"] for r in rows)
    if all_ok:
        verdict = "ineffective"
        why = "all criteria hold"
    elif useful and not harmful:
        verdict = "useful"
        why = "full significantly better in at least one test, no-corner in none"
    elif harmful and not useful:
        verdict = "harmful"
        why = "no-corner significantly better in at least one test, full in none"
    elif useful and harmful:
        verdict = "mixed"
        why = "full significantly better in some tests and no-corner in others"
    else:
        verdict = "mixed"
        why = "failed criteria: " + "; ".join(
            f"{r['criterion']} ({r['detail']})" for r in rows if not r["ok"])
    rows.append({"criterion": "VERDICT", "ok": all_ok,
                 "detail": f"{verdict}: {why}"})
    return pd.DataFrame(rows)


# --------------------------------------------------------------- summarize
def cmd_summarize(args) -> None:
    games = load_merged()
    games.to_csv(RES / "phase6_games.csv", index=False)
    summ = summary_rows(games)
    summ.to_csv(RES / "phase6_summary.csv", index=False)
    paired = build_paired(games)
    paired.to_csv(RES / "phase6_paired.csv", index=False)
    build_sweep(games).to_csv(RES / "phase6_corner_sweep.csv", index=False)
    timing = write_timing_summary()
    checks = build_checks(games)
    checks.to_csv(RES / "phase6_checks.csv", index=False)
    print(checks.groupby("check")["ok"].agg(["count", "all"]).to_string())
    if not checks["ok"].all():
        print("CHECK FAILURES:")
        print(checks[~checks["ok"]].to_string())
        sys.exit(1)
    pool = load_board_pool()
    build_board_pool_file(pool)
    agree, info = build_agreement(pool)
    agree.to_csv(RES / "phase6_corner_agreement.csv", index=False)
    verdict = build_verdict(paired, info)
    verdict.to_csv(RES / "phase6_corner_verdict.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 60,
                           "display.max_colwidth", 120):
        print(summ[["bot", "seed_range", "games", "mean_score", "median_score",
                    "reach_2048_n", "reach_2048_rate", "reach_1024_rate",
                    "reach_4096_rate", "ms_mean_move_weighted",
                    "timing_comparable"]].to_string(index=False))
        print(paired.drop(columns=["bootstrap_seed", "n_bootstrap"]).to_string(index=False))
        print(agree.to_string(index=False))
        print(verdict.to_string(index=False))
        print(timing.to_string(index=False))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--tag", required=True)
    r.add_argument("--job", action="append", required=True)
    r.add_argument("--boards", action="store_true")
    r.add_argument("--timing-comparable", action="store_true",
                   help="mark timing as comparable (default: not comparable)")
    t = sub.add_parser("timing")
    t.add_argument("--seeds", default="0-9")
    sub.add_parser("summarize")
    args = ap.parse_args()
    {"run": cmd_run, "timing": cmd_timing, "summarize": cmd_summarize}[args.cmd](args)


if __name__ == "__main__":
    main()
