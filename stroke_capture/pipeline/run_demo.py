#!/usr/bin/env python3
"""
run_demo.py - the full re:VIVE pipeline on one recorded drawing, end to end:

  recorded session ──render──► "photo" ──photo_to_strokes──► strokes (shape only)
        │                                                        │
        │                                          predict.py: A path only / B model
        ▼                                                        ▼
  C replay (truth)        compare A, B, C  ◄──────────────  export_robot.py (CSV per condition)

The model is trained WITHOUT the demo session, so the demo is a fair, unseen drawing.
The "photo" is a rendering of the recorded strokes (line width from pressure) until real
photos of the sheets exist; swap in a real photo with --photo (+ --extent or corners).

    python run_demo.py --data data --session 20261201_143451 --epochs 80
    -> demo_<session>/  photo.png, A/B/C robot CSVs, recon JSONs, compare.png, metrics.json
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as c            # noqa: E402
import export_robot as E      # noqa: E402
import photo_to_strokes as P  # noqa: E402
import predict as PR          # noqa: E402
import train as T             # noqa: E402


def match(found, truth):
    """Pair each found stroke with the recorded stroke it lies on (mean distance < 3 mm)."""
    trees = [cKDTree(t["pts"][:, :2]) for t in truth]
    pairs = []
    for f in found:
        d = [tr.query(f["pts"][:, :2])[0].mean() for tr in trees]
        j = int(np.argmin(d))
        if d[j] < 3.0:
            pairs.append((f, truth[j]))
    return pairs


def oriented_like(f, t):
    """Copy of f flipped to run the same way as the recorded stroke t."""
    a = np.linalg.norm(f["pts"][0, :2] - t["pts"][0, :2]) + np.linalg.norm(f["pts"][-1, :2] - t["pts"][-1, :2])
    b = np.linalg.norm(f["pts"][-1, :2] - t["pts"][0, :2]) + np.linalg.norm(f["pts"][0, :2] - t["pts"][-1, :2])
    g = dict(f)
    if b < a:
        g["pts"] = f["pts"][::-1].copy()
    return g, b >= a


def errors(pred, truth_stroke):
    idx = cKDTree(truth_stroke["pts"][:, :2]).query(pred["pts"][:, :2])[1]
    T_ = truth_stroke["pts"][idx]
    return {k: np.abs(pred["pts"][:, c.C[k]] - T_[:, c.C[k]]) for k in ("depth", "speed", "tilt")}


def summarise(pairs_pred):
    acc = {k: [] for k in ("depth", "speed", "tilt")}
    for p, t in pairs_pred:
        for k, v in errors(p, t).items():
            acc[k].append(v)
    return {k: round(float(np.concatenate(v).mean()), 2) for k, v in acc.items()}


def compare_png(path, photo, conds, extent):
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, axs = plt.subplots(1, 1 + len(conds), figsize=(4.2 * (1 + len(conds)), 4.6))
    axs[0].imshow(photo, cmap="gray"); axs[0].set_title("input photo")
    for ax, (name, strokes) in zip(axs[1:], conds):
        img, _ = c.render(strokes, extent=extent)
        ax.imshow(img, cmap="gray"); ax.set_title(name)
    for ax in axs:
        ax.axis("off")
    fig.tight_layout(); fig.savefig(path, dpi=110); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--session", required=True)
    ap.add_argument("--sim", default=None, help="simulated strokes added to training")
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--photo", default=None, help="real photo instead of the rendering")
    ap.add_argument("--extent", type=float, nargs=4, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--learned-order", action="store_true",
                    help="order/direction from ai/order_model.py, trained on the OTHER sessions only")
    a = ap.parse_args()
    out = a.out or f"demo_{a.session}"
    os.makedirs(out, exist_ok=True)

    real = c.load_recorded(a.data)
    truth = sorted([s for s in real if s["session"] == a.session], key=lambda s: s["order"])
    train = [s for s in real if s["session"] != a.session] + (c.load_strokes(a.sim)[0] if a.sim else [])
    if not truth or not train:
        raise SystemExit("Need the demo session and at least one other session.")
    print(f"Demo drawing {a.session}: {len(truth)} recorded strokes; training on {len(train)} other strokes")
    model, ym, ys, _ = T.train_model(train, a.epochs, 48, 3e-3, 0)

    # 1. photo
    if a.photo:
        gray = P.load_gray(a.photo); extent = a.extent
    else:
        img, extent = c.render(truth)
        gray = img.astype(float) / 255
        from PIL import Image
        Image.fromarray(img).save(os.path.join(out, "photo.png"))
    # 2. photo -> strokes
    found, _, _ = P.photo_to_strokes(gray, extent)
    if a.learned_order:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ai"))
        import order_model as OM
        found = OM.apply(found, OM.fit_on([s for s in real if s["session"] != a.session]))
        print("Order and direction: learned order model (trained without this drawing)")
    pairs = match(found, truth)
    print(f"Photo -> {len(found)} strokes found, {len(pairs)} matched to recorded strokes")
    # 3. manner: A path only, B model (direction as guessed), B* model (true direction)
    shapes = [f for f, _ in pairs]
    A = PR.apply_path_only(shapes)
    B = PR.apply_model(shapes, model, ym, ys)
    fixed = [oriented_like(f, t) for f, t in pairs]
    dir_ok = int(sum(bool(ok) for _, ok in fixed))
    Bt = PR.apply_model([g for g, _ in fixed], model, ym, ys)
    tr = [t for _, t in pairs]
    metrics = {"strokes_recorded": len(truth), "strokes_found": len(found), "strokes_matched": len(pairs),
               "direction_guessed_right": dir_ok,
               "direction_from": "learned order model" if a.learned_order else "top-left rule",
               "mae_A_path_only": summarise(zip(A, tr)),
               "mae_B_model_guessed_direction": summarise(zip(B, tr)),
               "mae_B_model_true_direction": summarise(zip(Bt, tr)),
               "units": {"depth": "mm", "speed": "mm/s", "tilt": "deg"},
               "note": "photo is a rendering of the recorded strokes" if not a.photo else "real photo"}
    # 4. robot files per condition
    for name, S in [("A_path_only", A), ("B_model", B), ("C_replay", truth)]:
        rows = E.robot_rows(S)
        E.write_csv(os.path.join(out, f"{name}_robot.csv"), rows)
        E.write_recon(os.path.join(out, f"{name}_recon.json"), S, f"{a.session} {name}", "photo.png", extent)
    compare_png(os.path.join(out, "compare.png"), gray,
                [("A path only (no AI)", A), ("B our model", B), ("C replay (recorded)", truth)], extent)
    json.dump(metrics, open(os.path.join(out, "metrics.json"), "w"), indent=1)
    print(json.dumps(metrics, indent=1))
    print(f"Wrote {out}/")


if __name__ == "__main__":
    main()
