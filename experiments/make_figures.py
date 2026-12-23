"""Phase 9 figures: plots numbers that already exist in results/ CSV files (no games run).

Run from the repo root:
    python -m experiments.make_figures
Writes three PNGs to results/figures/ and prints every plotted number.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from experiments.common import REPO

RES = REPO / "results"
OUT = RES / "figures"
BOTS = ["random", "corner", "lookahead-1", "lookahead-2", "lookahead-3"]
TEXT, MUTED, GRID, BLUE = "#191919", "#666666", "#e5e5e5", "#257de0"

plt.rcParams.update({
    "figure.facecolor": "#ffffff", "axes.facecolor": "#ffffff", "savefig.facecolor": "#ffffff",
    "text.color": TEXT, "axes.labelcolor": TEXT, "axes.edgecolor": GRID,
    "xtick.color": MUTED, "ytick.color": MUTED, "font.size": 10,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": False, "axes.axisbelow": True,
})


def style_hgrid(ax, axis="y"):
    ax.grid(axis=axis, color=GRID, linewidth=0.8)


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    try:
        fig.savefig(path, dpi=150, metadata={"Software": None})
    except TypeError:
        fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"wrote {path}")


def sig3(x):
    return f"{x:.3g}"


def reach_2048(s):
    print("== reach_2048.png (results/phase5_summary.csv)")
    rows = [s.loc[b] for b in BOTS]
    rate = [r.reach_2048_rate * 100 for r in rows]
    low = [max(0.0, r.reach_2048_wilson_low * 100) for r in rows]
    high = [r.reach_2048_wilson_high * 100 for r in rows]
    ms = [r.mean_ms_per_move for r in rows]
    for b, r, lo, hi, m in zip(BOTS, rate, low, high, ms):
        print(f"{b}: reach={r:.1f}% wilson=[{lo:.2f}, {hi:.2f}] mean_ms_per_move={float(m)!r} ({sig3(m)})")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = range(len(BOTS))
    err = [[max(0.0, r - lo) for r, lo in zip(rate, low)], [max(0.0, hi - r) for r, hi in zip(rate, high)]]
    ax.bar(x, rate, width=0.6, color=BLUE, zorder=2)
    ax.errorbar(x, rate, yerr=err, fmt="none", ecolor=MUTED, elinewidth=1, capsize=4, capthick=1, zorder=3)
    for xi, r, hi in zip(x, rate, high):
        ax.text(xi + 0.33, max(r, 0) , f"{r:.0f}%", ha="left", va="bottom", color=TEXT, fontsize=10)
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{b}\n{sig3(m)} ms/move" for b, m in zip(BOTS, ms)])
    ax.set_ylim(0, 100)
    ax.set_ylabel("Games reaching 2048 (%)")
    style_hgrid(ax)
    ax.set_title("2048 reach rate, 100 games per bot (seeds 0-99)", loc="left", color=TEXT, pad=22)
    ax.text(0, 1.03, "Error bars: Wilson 95% CI", transform=ax.transAxes, color=MUTED, fontsize=9)
    fig.tight_layout()
    save(fig, "reach_2048.png")


def max_tile(s):
    print("== max_tile_distribution.png (results/phase5_summary.csv)")
    ramp = ["#84b9f3", "#6aabf1", "#519ced", "#257de0", "#2370cd", "#1b64be", "#0f4a96", "#0e3d7e"]
    light = {"#84b9f3", "#6aabf1", "#519ced"}
    small = [f"n_max_tile_{t}" for t in (8, 16, 32, 64)]
    segs = {"<=64": s[small].sum(axis=1)}
    for t in (128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768, 65536, 131072):
        col = f"n_max_tile_{t}"
        if s.loc[BOTS, col].sum() > 0:
            segs[str(t)] = s[col]
    assert len(segs) <= len(ramp), segs.keys()
    colors = dict(zip(segs, ramp))
    fig, ax = plt.subplots(figsize=(8, 4.5))
    y = list(range(len(BOTS)))[::-1]  # random at top
    left = [0.0] * len(BOTS)
    for name, ser in segs.items():
        vals = [int(ser[b]) for b in BOTS]
        ax.barh(y, vals, left=left, height=0.6, color=colors[name], edgecolor="white",
                linewidth=1.5, label=name, zorder=2)
        for yi, v, l in zip(y, vals, left):
            if v >= 8:
                ax.text(l + v / 2, yi, str(v), ha="center", va="center", fontsize=9,
                        color=TEXT if colors[name] in light else "white")
        left = [l + v for l, v in zip(left, vals)]
    for name, ser in segs.items():
        print(f"{name}: " + ", ".join(f"{b}={int(ser[b])}" for b in BOTS))
    ax.set_yticks(y)
    ax.set_yticklabels(BOTS)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Games (of 100)")
    style_hgrid(ax, "x")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(title="Max tile", ncol=len(segs), loc="lower center", bbox_to_anchor=(0.5, 1.0),
              frameon=False, fontsize=9, title_fontsize=9, handlelength=1, columnspacing=1.0,
              handletextpad=0.4, labelcolor=MUTED, alignment="left")
    ax.set_title("Max tile reached, 100 games per bot", loc="left", color=TEXT, pad=40)
    fig.tight_layout()
    save(fig, "max_tile_distribution.png")


def timing(t):
    print("== time_per_move_by_depth.png (results/lookahead_timing.csv, use_tt=True, bucket=all)")
    d = t[(t.use_tt.astype(str) == "True") & (t.bucket.astype(str) == "all")].sort_values("depth")
    if d.empty:
        raise SystemExit("no use_tt=True bucket=all rows in lookahead_timing.csv")
    depths = d.depth.tolist()
    ms = d.mean_ms.tolist()
    n = d.n_boards.tolist()
    for dp, m, nb in zip(depths, ms, n):
        print(f"depth {dp}: mean_ms={float(m)!r} n_boards={nb}")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(depths, ms, color=BLUE, linewidth=2, marker="o", markersize=8, zorder=3)
    ax.axhline(100, color=MUTED, linestyle="--", linewidth=1, zorder=1)
    ax.text(depths[0] - 0.2, 100 * 1.12, "100 ms budget", color=MUTED, fontsize=9, ha="left", va="bottom")
    for dp, m in zip(depths, ms):
        ax.annotate(f"{m:.3g} ms" if m < 1 else f"{m:.2f} ms" if m < 100 else f"{m:.0f} ms",
                    (dp, m), textcoords="offset points", xytext=(-9, 9), ha="right",
                    fontsize=10, color=TEXT)
    ax.set_yscale("log")
    ax.set_ylim(0.007, 600)
    ax.set_xlim(depths[0] - 0.3, depths[-1] + 0.3)
    ax.set_xticks(depths)
    ax.set_xticklabels([f"lookahead-{dp}" for dp in depths])
    ax.set_ylabel("Mean time per move (ms, log scale)")
    style_hgrid(ax)
    ax.minorticks_off()
    ax.set_title("Time per move by lookahead depth", loc="left", color=TEXT, pad=22)
    big = max(n); small = min(n)
    lo_depths = [dp for dp, nb in zip(depths, n) if nb == big]
    hi_depths = [dp for dp, nb in zip(depths, n) if nb == small]
    note = (f"Phase 4 timing pool; depth {hi_depths[0]}: {small} boards, depths "
            f"{lo_depths[0]}-{lo_depths[-1]}: {big} boards; depth {hi_depths[0]} is not a registered bot")
    ax.text(0, 1.03, note, transform=ax.transAxes, color=MUTED, fontsize=9)
    fig.tight_layout()
    save(fig, "time_per_move_by_depth.png")


def main():
    s = pd.read_csv(RES / "phase5_summary.csv").set_index("bot")
    t = pd.read_csv(RES / "lookahead_timing.csv")
    reach_2048(s)
    max_tile(s)
    timing(t)


if __name__ == "__main__":
    main()
