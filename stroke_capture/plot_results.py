"""Figure of all validated training runs, for slides and reports.

    python plot_results.py        -> data/training/results.png

Left: score per run (mean skill on depth, speed, tilt vs the "average stroke" baseline,
on sessions the model never saw). Right: skill per target, dots = the cross-validation folds.
Blue = better than the baseline, red = worse.
"""
import glob
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "data", "training", "runs")
OUT = os.path.join(HERE, "data", "training", "results.png")
BETTER, WORSE, INK, MUTED, GRID = "#0a6cff", "#d0344f", "#1c1c1a", "#6c6b66", "#e3e1da"
TARGETS = [("depth_mm", "depth (pressure)"), ("speed_mm_s", "speed"), ("tilt_deg", "pen tilt")]


def load():
    runs = []
    for p in sorted(glob.glob(os.path.join(RUNS, "*", "run.json"))):
        r = json.load(open(p))
        if r.get("validation") and r.get("score") is not None:
            r["label"] = r["name"].replace("lstm_", "").replace("_", " ")
            runs.append(r)
    return runs


def lim(vals):
    m = max(abs(v) for v in vals) * 1.3
    st = 0.1 if m > 0.3 else 0.05
    return max(0.1, -(-m // st) * st)


def bars(ax, labels, vals, dots=None, L=0.1, title=""):
    y = list(range(len(labels)))[::-1]
    ax.barh(y, vals, height=0.5 if dots else 0.42, color=[BETTER if v >= 0 else WORSE for v in vals], zorder=2)
    for yi, v in zip(y, vals):
        txt = f"{v:+.0%}".replace("-", "−")
        if dots:      # value column on the right, clear of the fold dots
            ax.text(1.02, yi, txt, transform=ax.get_yaxis_transform(), va="center", ha="left",
                    color=INK, fontsize=10, fontweight="bold")
        else:
            ax.text(v + (0.03 * L if v >= 0 else -0.03 * L), yi, txt, va="center",
                    ha="left" if v >= 0 else "right", color=INK, fontsize=10, fontweight="bold")
    if dots:
        for yi, ds in zip(y, dots):
            ax.scatter(ds, [yi] * len(ds), s=18, color=INK, alpha=0.55, edgecolor="white", linewidth=0.8, zorder=3)
    ax.axvline(0, color=MUTED, lw=1.4, zorder=1)
    ax.set_xlim(-L, L); ax.set_yticks(y); ax.set_yticklabels(labels, color=INK)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:+.0%}".replace("-", "−") if v else "0%"))
    ax.grid(axis="x", color=GRID, zorder=0); ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID); ax.tick_params(colors=MUTED, length=0)
    ax.set_title(title, loc="left", fontsize=11.5, color=INK, fontweight="bold")


def main():
    runs = load()
    if not runs:
        raise SystemExit("no validated runs yet (run experiment.py)")
    labels = [r["label"] for r in runs]
    fig = plt.figure(figsize=(12, 2.2 + 0.55 * len(runs) * 2))
    gs = fig.add_gridspec(3, 2, width_ratios=[1, 1.15], hspace=0.9, wspace=0.35)
    ax = fig.add_subplot(gs[:, 0])
    bars(ax, labels, [r["score"] for r in runs], L=lim([r["score"] for r in runs]), title="Score by run")
    tvals = [v for r in runs for k, _ in TARGETS for v in [r["metrics"]["skill"][k]] + [f["skill"][k] for f in r["metrics"]["folds"]]]
    L = lim(tvals)
    for i, (k, name) in enumerate(TARGETS):
        a = fig.add_subplot(gs[i, 1])
        bars(a, labels, [r["metrics"]["skill"][k] for r in runs],
             [[f["skill"][k] for f in r["metrics"]["folds"]] for r in runs], L=L, title=f"Skill on {name}")
    n = runs[-1]["dataset"]
    fig.suptitle("re:VIVE path → manner model: error vs the 'average stroke' baseline on unseen sessions",
                 x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK)
    fig.text(0.01, 0.005, f"{n} · 5-fold cross-validation by session · blue = better than baseline, red = worse "
             "· dots = individual folds", fontsize=9, color=MUTED)
    fig.savefig(OUT, dpi=160, bbox_inches="tight", facecolor="white")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
