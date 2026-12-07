#!/usr/bin/env python3
"""
make_media.py - the graphs and animations used in the top-level README.md.

Reads only files that are in the repo (stroke database, training runs, pipeline examples)
and writes PNG graphs + GIF animations next to this script:

    python Docs/readme/make_media.py          (from the repo root)

Needs: numpy, matplotlib, pillow.
Colour roles are kept the same in every graph:
    grey   = no-AI baseline / rule
    blue   = trained on our Vive recordings
    orange = uses DifferSketching (public tablet sketches)
"""
import csv
import gzip
import json
import os

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SC = os.path.join(ROOT, "stroke_capture")
RUNS = os.path.join(SC, "data", "training", "runs")

SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
GREY, BLUE, ORANGE = "#9a9893", "#2a78d6", "#eb6834"
PENCIL = "#2b2b2b"

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.axisbelow": True,
})


def out(name):
    return os.path.join(HERE, name)


def run(name):
    return json.load(open(os.path.join(RUNS, name, "run.json")))


# ------------------------------------------------------------------ graphs ----
def fig_dataset():
    rows = list(csv.DictReader(open(os.path.join(SC, "data", "sessions.csv"))))
    rows = [r for r in rows if r["status"] == "ok"]
    rows.sort(key=lambda r: r["session_id"])
    n = np.cumsum([int(r["ok_strokes"]) for r in rows])
    x = np.arange(1, len(rows) + 1)
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.plot(x, n, color=BLUE, lw=2)
    ax.plot(x, n, "o", ms=5, color=BLUE, mec=SURFACE, mew=1.5)
    trained = int(np.searchsorted(n, 1075)) + 1      # the 2026-12-04 runs used 1,075 strokes
    ax.axvline(trained + 0.5, color=GREY, lw=1, ls=(0, (3, 3)))
    ax.text(trained + 0.8, n[-1] * 0.08, "latest models trained\non ~1,075 strokes", color=INK2, fontsize=9)
    ax.annotate(f"{n[-1]:,} usable strokes", (x[-1], n[-1]), xytext=(-8, 6), textcoords="offset points",
                ha="right", color=INK, fontsize=10, fontweight="bold")
    ax.set_xlabel("recording session (in order)")
    ax.set_ylabel("usable strokes, cumulative")
    ax.set_title("Vive pen dataset: usable strokes recorded so far", loc="left")
    ax.set_xlim(0.5, x[-1] + 0.5)
    ax.set_ylim(0, n[-1] * 1.12)
    fig.tight_layout()
    fig.savefig(out("dataset_growth.png"), dpi=150)
    plt.close(fig)
    return len(rows), int(n[-1])


def fig_manner():
    ds, rec = run("20261204_095821_lstm_differsketching_pretrain"), run("20261204_095821_lstm_loso_recordings_only")
    targets = [("depth_mm", "Depth (pressure)", "mm"), ("speed_mm_s", "Speed", "mm/s"), ("tilt_deg", "Tilt", "°")]
    series = [("Baseline: average stroke", GREY, ds["metrics"]["test_mae_baseline"]),
              ("LSTM, our recordings only", BLUE, rec["metrics"]["test_mae_model"]),
              ("LSTM, DifferSketching pre-trained", ORANGE, ds["metrics"]["test_mae_model"])]
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.4))
    for ax, (k, title, unit) in zip(axes, targets):
        vals = [s[2][k] for s in series]
        bars = ax.bar(range(3), vals, color=[s[1] for s in series], width=0.7, edgecolor=SURFACE, linewidth=2)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v, f"{v:.1f}" if v > 5 else f"{v:.2f}",
                    ha="center", va="bottom", fontsize=9, color=INK)
        ax.set_title(f"{title} error ({unit})", loc="left", fontsize=10)
        ax.set_xticks([])
        ax.set_ylim(0, max(vals) * 1.2)
        ax.grid(axis="x", visible=False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=s[1]) for s in series]
    fig.legend(handles, [s[0] for s in series], loc="lower center", ncol=3, frameon=False, fontsize=9)
    fig.suptitle("How each stroke is drawn: error on unseen Vive sessions (lower is better)",
                 x=0.01, ha="left", fontweight="bold", fontsize=11)
    fig.tight_layout(rect=(0, 0.1, 1, 0.95))
    fig.savefig(out("manner_errors.png"), dpi=150)
    plt.close(fig)


def fig_order():
    s = run("20261204_095821_lstm_differsketching_pretrain")["order_model"]["summary"]
    rows = [("Rule: top-left, upper end first", GREY, s["rule"]["direction_right"]),
            ("Rule: nearest stroke next", GREY, s["nearest"]["direction_right"]),
            ("Learned, our recordings", BLUE, s["recordings"]["direction_right"]),
            ("Learned, DifferSketching only", ORANGE, s["differsketching"]["direction_right"])]
    if "both" in s:
        rows.append(("Learned, both", ORANGE, s["both"]["direction_right"]))
    if "both_balanced" in s:
        rows.append(("Learned, both, weighted equally", ORANGE, s["both_balanced"]["direction_right"]))
    fig, ax = plt.subplots(figsize=(8, 3.5))
    y = np.arange(len(rows))[::-1]
    ax.barh(y, [r[2] * 100 for r in rows], color=[r[1] for r in rows], height=0.62, edgecolor=SURFACE, linewidth=2)
    for yi, r in zip(y, rows):
        ax.text(r[2] * 100 + 1, yi, f"{r[2] * 100:.0f}%", va="center", fontsize=9)
    ax.axvline(50, color=INK2, lw=1, ls=(0, (3, 3)))
    ax.text(50.5, y[-1] - 0.55, "coin flip", fontsize=8.5, color=INK2, va="center")
    ax.set_yticks(y, [r[0] for r in rows])
    ax.set_xlim(0, 80)
    ax.set_ylim(y[-1] - 0.9, y[0] + 0.5)
    ax.set_xlabel("strokes started from the right end (%)")
    fig.suptitle("Which end does the pen start from? (19 held-out recorded drawings)", x=0.01, ha="left", fontweight="bold", fontsize=11)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(out("order_direction.png"), dpi=150)
    plt.close(fig)


def fig_versions():
    names = [("20261201_165723_lstm_v1_cv", "v1"), ("20261201_170738_lstm_v2_shape", "v2 +shape"),
             ("20261201_172050_lstm_v3_rel_depth", "v3 rel. depth"), ("20261202_140053_lstm_v4_more_data", "v4 more data")]
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.2), sharey=True)
    for ax, (k, title) in zip(axes, [("depth_mm", "Depth"), ("speed_mm_s", "Speed"), ("tilt_deg", "Tilt")]):
        v = [run(n)["metrics"]["skill"][k] * 100 for n, _ in names]
        cols = [BLUE if x > 0 else GREY for x in v]
        b = ax.bar(range(len(v)), v, color=cols, width=0.7, edgecolor=SURFACE, linewidth=2)
        for bi, x in zip(b, v):
            ax.text(bi.get_x() + bi.get_width() / 2, x + (1 if x >= 0 else -1), f"{x:+.0f}%",
                    ha="center", va="bottom" if x >= 0 else "top", fontsize=8.5)
        ax.axhline(0, color=INK2, lw=1)
        ax.set_xticks(range(len(v)), [l for _, l in names], rotation=30, ha="right", fontsize=8.5)
        ax.set_title(title, loc="left", fontsize=10)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("better than baseline (%)")
    axes[0].set_ylim(-50, 30)
    fig.suptitle("Model versions v1–v4 (5-fold cross-validation by session): above 0 = learned something",
                 x=0.01, ha="left", fontweight="bold", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(out("model_versions.png"), dpi=150)
    plt.close(fig)


def _strokes_xyd(path_json):
    d = json.load(open(path_json))
    return d, [np.asarray(s["points"], float) for s in d["strokes"]]


def _width(depth, lo, hi, wmin=0.6, wmax=2.6):
    """Pen lower (smaller depth) = pressing harder = thicker line."""
    f = np.clip((hi - depth) / max(hi - lo, 1e-6), 0, 1)
    return wmin + f * (wmax - wmin)


def fig_cubes_pipeline():
    E = os.path.join(SC, "pipeline", "examples", "cubes")
    photo = Image.open(os.path.join(E, "cubes_photo.webp")).convert("RGB")
    clean = Image.open(os.path.join(E, "cubes_clean.png"))
    _, S = _strokes_xyd(os.path.join(E, "cubes_B_model_recon.json"))
    alld = np.concatenate([s[:, 2] for s in S])
    lo, hi = np.percentile(alld, [5, 95])
    fig, axes = plt.subplots(1, 4, figsize=(12, 4.2))
    axes[0].imshow(photo.crop((150, 470, 1480, 2000)))
    axes[0].set_title("1 · Phone photo", loc="left", fontsize=10)
    axes[1].imshow(clean, cmap="gray")
    axes[1].set_title("2 · Ruled lines removed", loc="left", fontsize=10)
    cmap = plt.get_cmap("Blues")
    for i, s in enumerate(S):
        axes[2].plot(s[:, 0], s[:, 1], color=cmap(0.3 + 0.7 * i / (len(S) - 1)), lw=1.3)
    axes[2].set_title(f"3 · {len(S)} strokes found\n(light → dark = drawing order)", loc="left", fontsize=10)
    for s in S:
        pts = s[:, :2].reshape(-1, 1, 2)
        seg = np.concatenate([pts[:-1], pts[1:]], 1)
        axes[3].add_collection(LineCollection(seg, linewidths=_width(s[1:, 2], lo, hi), colors=PENCIL, capstyle="round"))
    axes[3].set_title("4 · Predicted pressure\n(thicker = pressing harder)", loc="left", fontsize=10)
    for ax in axes:
        ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
        for sp in ax.spines.values():
            sp.set_visible(False)
    for ax in axes[2:]:
        ax.set_aspect("equal"); ax.autoscale()
    fig.tight_layout()
    fig.savefig(out("cubes_pipeline.png"), dpi=130)
    plt.close(fig)


# -------------------------------------------------------------- animations ----
def _canvas_to_img(fig):
    fig.canvas.draw()
    return Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3].copy())


def _save_gif(frames, path, ms=70, hold=25):
    frames = frames + [frames[-1]] * hold
    pal = frames[len(frames) // 2].quantize(colors=64, method=Image.Quantize.MEDIANCUT)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    q[0].save(path, save_all=True, append_images=q[1:], duration=ms, loop=0, optimize=True)


def _timeline(S, air_s=0.25):
    """Each stroke's own timing; a fixed short pen-up pause between strokes."""
    T, t = [], 0.0
    for s in S:
        ts = s[:, 3] - s[0, 3] if s.shape[1] > 3 else np.linspace(0, len(s) / 60, len(s))
        T.append(t + ts)
        t = T[-1][-1] + air_s
    return T, t


def anim_drawing(S, path, title, n_frames=150, depth_label="height above board", trace=True, size=(5.2, 6.4)):
    alld = np.concatenate([s[:, 2] for s in S])
    lo, hi = np.percentile(alld, [5, 95])
    T, total = _timeline(S)
    xy = np.concatenate([s[:, :2] for s in S])
    x0, y0 = xy.min(0) - 6
    x1, y1 = xy.max(0) + 6
    times = np.linspace(0, total, n_frames)
    # flattened time series for the depth trace
    tt = np.concatenate(T)
    dd = np.concatenate([s[:, 2] for s in S])
    frames = []
    for tf in times:
        if trace:
            fig = plt.figure(figsize=size)
            ax = fig.add_axes([0.04, 0.24, 0.92, 0.68])
            ax2 = fig.add_axes([0.12, 0.06, 0.84, 0.13])
        else:
            fig = plt.figure(figsize=size)
            ax = fig.add_axes([0.04, 0.04, 0.92, 0.86])
        ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal")
        ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
        for sp in ax.spines.values():
            sp.set_visible(False)
        cur, k_cur = None, -1
        for k, (s, ts) in enumerate(zip(S, T)):
            m = ts <= tf
            if m.sum() < 2:
                if m.sum() == 1:
                    cur, k_cur = s[0], k
                continue
            p = s[m]
            seg = np.concatenate([p[:-1, None, :2], p[1:, None, :2]], 1)
            ax.add_collection(LineCollection(seg, linewidths=_width(p[1:, 2], lo, hi), colors=PENCIL, capstyle="round"))
            if not m.all():
                cur, k_cur = p[-1], k
        drawing = cur is not None
        if not drawing:                                   # pen in the air: at the end of the last stroke
            done = [k for k, ts in enumerate(T) if ts[-1] <= tf]
            cur = S[done[-1]][-1] if done else S[0][0]
        ax.plot(cur[0], cur[1], "o", ms=11, mfc="none", mec=ORANGE if drawing else GREY, mew=2)
        ax.plot(cur[0], cur[1], "o", ms=3, color=ORANGE if drawing else GREY)
        state = f"drawing · stroke {k_cur + 1}/{len(S)}" if drawing else "pen up"
        fig.text(0.04, 0.955, title, fontsize=10.5, fontweight="bold", va="top")
        fig.text(0.04, 0.915, f"{state}   ·   t = {tf:4.1f} s", fontsize=9, color=INK2, va="top")
        if trace:
            ax2.plot(tt, dd, color=GRID, lw=0.8)
            m = tt <= tf
            ax2.plot(tt[m], dd[m], color=BLUE, lw=0.9)
            ax2.axvline(tf, color=ORANGE, lw=1)
            ax2.set_xlim(0, total); ax2.set_ylim(np.percentile(dd, 1) - 0.3, np.percentile(dd, 99) + 0.3)
            ax2.set_ylabel("mm", fontsize=8); ax2.tick_params(labelsize=7)
            ax2.set_title(depth_label + " (lower = pressing harder)", fontsize=8, loc="left", fontweight="normal")
        frames.append(_canvas_to_img(fig))
        plt.close(fig)
    _save_gif(frames, path)


def recorded_session(sid, max_strokes=None):
    d = json.load(gzip.open(os.path.join(SC, "data", "sessions", sid, "strokes.json.gz")))
    S = []
    for s in d["strokes"][:max_strokes]:
        if s["stats"]["length_mm"] < 3:
            continue
        a = np.array([[q["p"][0], q["p"][1], q["depth"], q["t"]] for q in s["samples"]], float)
        S.append(a[::2])
    return d["session"]["label"], S


def main():
    n_sessions, n_strokes = fig_dataset()
    if os.path.exists(os.path.join(RUNS, "20261204_095821_lstm_differsketching_pretrain", "run.json")):
        fig_manner()
        fig_order()
    else:
        print("DifferSketching runs not here (branch differsketching-pretrain): kept the existing "
              "manner_errors.png and order_direction.png")
    fig_versions()
    fig_cubes_pipeline()
    E = os.path.join(SC, "pipeline", "examples", "cubes")
    _, S = _strokes_xyd(os.path.join(E, "cubes_B_model_recon.json"))
    anim_drawing(S, out("cubes_from_photo.gif"), "Photo → strokes → model: the pen re-draws the sketch",
                 depth_label="predicted pen height")
    label, R = recorded_session("20261203_115729")
    anim_drawing(R, out("cubes_recorded.gif"), f"Real Vive recording: '{label}'",
                 depth_label="measured pen height")
    H = os.path.join(RUNS, "20261202_171700_pipeline_photo_to_robot", "recon", "1_house_B_model.json")
    _, S = _strokes_xyd(H)
    anim_drawing(S, out("house_from_drawing.gif"), "House: strokes + predicted manner", n_frames=90,
                 depth_label="predicted pen height", size=(4.6, 5.6))
    print(f"dataset: {n_sessions} sessions, {n_strokes} usable strokes")
    for f in sorted(os.listdir(HERE)):
        print(f"  {f:28s} {os.path.getsize(out(f)) / 1e3:7.0f} kB")


if __name__ == "__main__":
    main()
