"""Helpers shared by the experiment scripts (seeds, git, CIs, game rows)."""

from __future__ import annotations

import gzip
import math
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
BOOTSTRAP_SEED = 20261211
N_BOOT = 10_000
TILES = [2 ** k for k in range(3, 18)]  # histogram columns 8 .. 131072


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
    """Short HEAD hash, or "unknown" if git fails."""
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
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (float(centre - half), float(centre + half))


def bootstrap_ci_mean(x, n_boot: int = N_BOOT, seed: int = BOOTSTRAP_SEED):
    """95% percentile bootstrap CI of the mean."""
    x = np.asarray(x, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n_boot, len(x)))
    means = x[idx].mean(axis=1)
    return (float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))


def read_games(path: Path, cols: list[str]) -> pd.DataFrame:
    """Games CSV, or an empty frame with the given columns if it is missing."""
    if not path.exists():
        return pd.DataFrame(columns=cols)
    return pd.read_csv(path)


def read_done(path: Path) -> set[tuple[str, int]]:
    """Finished (bot, seed) pairs in a games CSV (empty set if missing/empty)."""
    if not path.exists() or path.stat().st_size == 0:
        return set()
    df = pd.read_csv(path)
    return {(b, int(s)) for b, s in zip(df["bot"], df["seed"])}


def game_metrics(rec):
    """Per-move timing stats and milestones of a GameRecord.

    Returns (t, stats): t is the move times in ms as a float array, stats is
    [mean, median, p95, max, n_over_100ms, move_to_512, move_to_1024,
    move_to_2048] (the timing/milestone columns of a games row).
    """
    t = np.asarray(rec.move_times_ms, dtype=float)
    ftm = dict(rec.first_move_to_tile)
    stats = [
        float(t.mean()), float(np.median(t)),
        float(np.percentile(t, 95)), float(t.max()),
        int((t > 100).sum()),
        ftm[512], ftm[1024], ftm[2048],
    ]
    return t, stats


def move_times_lines(bot: str, seed: int, t) -> str:
    """The "bot,seed,i,ms" lines (no header, 1-based move index) for one game."""
    return "".join(f"{bot},{seed},{i},{v:.5f}\n" for i, v in enumerate(t, 1))


def append_gzip(path: Path, text: str) -> None:
    """Append text as a new gzip member (pandas reads the concatenation)."""
    with gzip.open(path, "ab") as f:
        f.write(text.encode())
