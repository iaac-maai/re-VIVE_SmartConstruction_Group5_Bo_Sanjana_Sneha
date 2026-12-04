#!/usr/bin/env python3
"""
pretrain_differsketching.py - does pre-training the manner LSTM on DifferSketching help?

DifferSketching (Xiao et al., SIGGRAPH Asia 2022) holds thousands of tablet sketches of 3D objects
with pen pressure and timing, but no pen tilt and no 3D tip height. external_differsketching.py
turns them into pipeline strokes (depth = per-sketch pressure PROXY, tilt = missing).

Conditions, same model (train.py MannerLSTM), scored ONLY on real Vive recordings:
    scratch    train.py as it is: recordings only, 120 epochs, lr 3e-3
    pretrain   DifferSketching only (tilt/lean masked in the loss), then fine-tuned on
               the recordings: 60 epochs, lr 1e-3 (recipe fixed before seeing any result)
    ds_only    the pre-trained model with no fine-tuning (does a tablet hand transfer at all?)
Baselines from train.py: position profile, two-thirds power law.

Cross-validation exactly as train.py: leave one session (or person) out, 3 seeds. The
DifferSketching model is pre-trained once per seed; it never sees a recording, so it can be
reused for every fold. Each job is cached (resumable) and run in its own process.

    python pipeline/pretrain_differsketching.py --data data --ds data/external/differsketching/DifferSketching_Dataset
    python pipeline/pretrain_differsketching.py --data data --only scratch    # no dataset needed
"""
import argparse
import datetime as dt
import json
import multiprocessing as mp
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


# ------------------------------------------------------------------ jobs ----
def _setup():
    import torch
    torch.set_num_threads(1)             # many processes, one thread each: the LSTM is overhead-bound


def _load_real(data, sessions=None):
    """Recorded strokes, restricted to the FROZEN session list when given (people keep recording
    while an experiment runs; every job and condition must see the same recordings)."""
    import common as c
    real = c.load_recorded(data)
    return [s for s in real if s["session"] in set(sessions)] if sessions else real


def job(spec):
    """One training job; result is written to spec['out'] (JSON) and returned."""
    _setup()
    import torch
    import common as c  # noqa: F401
    import train as T
    if os.path.exists(spec["out"]):
        return json.load(open(spec["out"]))
    t0 = time.time()
    kind, seed = spec["kind"], spec["seed"]
    if kind == "pretrain":
        import external_differsketching as X
        ds = X.load_cached(spec["ds_cache"])
        rng = np.random.default_rng(1000 + seed)
        if spec["max_strokes"] and len(ds) > spec["max_strokes"]:
            ds = [ds[i] for i in rng.choice(len(ds), spec["max_strokes"], replace=False)]
        m, ym, ys, curve = T.train_model(ds, spec["epochs"], spec["hidden"], spec["lr"], seed, log_every=1)
        torch.save({"state_dict": m.state_dict(), "y_mean": ym, "y_std": ys, "n": len(ds), "curve": curve},
                   spec["out"].replace(".json", ".pt"))
        res = {"n_strokes": len(ds), "curve": curve}
    else:
        real = _load_real(spec["data"], spec.get("sessions"))
        g = spec["fold"]
        test = [s for s in real if T.group_of(s) == g]
        train = [s for s in real if T.group_of(s) != g]
        if kind == "scratch":
            m, ym, ys, _ = T.train_model(train, spec["epochs"], spec["hidden"], spec["lr"], seed)
        else:
            pre = torch.load(spec["pretrained"], weights_only=False)
            if kind == "ds_only":
                m = T.MannerLSTM(spec["hidden"]); m.load_state_dict(pre["state_dict"])
                ym, ys = pre["y_mean"], pre["y_std"]
            else:                                         # pretrain -> fine-tune on recordings
                m, ym, ys, _ = T.train_model(train, spec["epochs"], spec["hidden"], spec["lr"], seed,
                                             init=pre["state_dict"])
        res = T.score(T.predict(m, ym, ys, test), test)
    res["minutes"] = round((time.time() - t0) / 60, 2)
    json.dump(res, open(spec["out"], "w"))
    return res


def run_jobs(specs, workers):
    todo = [s for s in specs if not os.path.exists(s["out"])]
    print(f"{len(specs)} jobs, {len(specs) - len(todo)} cached, running {len(todo)} on {workers} processes", flush=True)
    if todo:
        ctx = mp.get_context("spawn")
        with ctx.Pool(workers, maxtasksperchild=1) as pool:
            for k, _ in enumerate(pool.imap_unordered(job, todo), 1):
                print(f"  {k}/{len(todo)} done  ({time.strftime('%H:%M')})", flush=True)
    return {s["key"]: json.load(open(s["out"])) for s in specs}


# ------------------------------------------------------------------ main ----
def main():
    import common as c
    import train as T
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--ds", default=os.path.join("data", "external", "differsketching", "DifferSketching_Dataset"),
                    help="unzipped DifferSketching dataset folder")
    ap.add_argument("--cache", default=os.path.join("data", "external", "differsketching", "cache"))
    ap.add_argument("--only", default=None, choices=[None, "scratch", "transfer"],
                    help="scratch: only the recordings-only jobs; transfer: only fine-tune + DS-only (needs the pretrained models)")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--hidden", type=int, default=48)
    ap.add_argument("--epochs", type=int, default=120, help="scratch (train.py default)")
    ap.add_argument("--lr", type=float, default=3e-3, help="scratch (train.py default)")
    ap.add_argument("--ft-epochs", type=int, default=60)
    ap.add_argument("--ft-lr", type=float, default=1e-3)
    ap.add_argument("--pre-epochs", type=int, default=8)
    ap.add_argument("--pre-lr", type=float, default=3e-3)
    ap.add_argument("--pre-max-strokes", type=int, default=40000)
    ap.add_argument("--workers", type=int, default=max(1, min(8, os.cpu_count() - 2)))
    ap.add_argument("--out", default=None, help="write a site run here (default data/training/runs/<id>)")
    ap.add_argument("--name", default="lstm_differsketching_pretrain")
    a = ap.parse_args()
    t0 = time.time()
    os.makedirs(a.cache, exist_ok=True)

    frozen = os.path.join(a.cache, "sessions_frozen.json")
    if not os.path.exists(frozen):
        json.dump(sorted({s["session"] for s in c.load_recorded(a.data)}), open(frozen, "w"), indent=1)
    sessions = json.load(open(frozen))
    real = _load_real(a.data, sessions)
    groups = sorted({T.group_of(s) for s in real})
    print(f"{len(real)} recorded strokes, {len(groups)} sessions/people (leave-one-out folds); "
          f"session list frozen in {frozen}")
    common = {"data": os.path.abspath(a.data), "hidden": a.hidden, "sessions": sessions}
    J = lambda **kw: dict(common, **kw)

    scratch = [J(kind="scratch", fold=g, seed=s, epochs=a.epochs, lr=a.lr, key=f"scratch|{g}|{s}",
                 out=os.path.join(a.cache, f"scratch_{g}_s{s}_e{a.epochs}.json"))
               for s in range(a.seeds) for g in groups]
    if a.only == "scratch":
        run_jobs(scratch, a.workers)
        print(f"done in {(time.time() - t0) / 60:.0f} min")
        return

    import external_differsketching as X
    ds_cache = os.path.join(a.cache, "differsketching_strokes.pkl")
    if not os.path.exists(ds_cache):
        X.build_cache(a.ds, ds_cache)
    info = X.cache_info(ds_cache)
    print(f"DifferSketching: {info['n_strokes']} strokes from {info['n_sketches']} sketches "
          f"({info['mm_per_px']:.3f} mm per px)")
    pre = [J(kind="pretrain", seed=s, epochs=a.pre_epochs, lr=a.pre_lr, max_strokes=a.pre_max_strokes,
             ds_cache=os.path.abspath(ds_cache), key=f"pretrain|{s}",
             out=os.path.join(a.cache, f"pretrain_s{s}_e{a.pre_epochs}_n{a.pre_max_strokes}.json"))
           for s in range(a.seeds)]
    # pre-training and recordings-only jobs do not depend on each other: run them together
    R = run_jobs(pre + ([] if a.only == "transfer" else scratch), a.workers)
    ptf = lambda s: os.path.abspath(pre[s]["out"].replace(".json", ".pt"))
    tag = f"e{a.pre_epochs}_n{a.pre_max_strokes}"
    ft = [J(kind="finetune", fold=g, seed=s, epochs=a.ft_epochs, lr=a.ft_lr, pretrained=ptf(s), key=f"pretrain|{g}|{s}",
            out=os.path.join(a.cache, f"ft_{g}_s{s}_{tag}_e{a.ft_epochs}.json"))
          for s in range(a.seeds) for g in groups]
    zs = [J(kind="ds_only", fold=g, seed=s, pretrained=ptf(s), key=f"ds_only|{g}|{s}",
            out=os.path.join(a.cache, f"dsonly_{g}_s{s}_{tag}.json"))
          for s in range(a.seeds) for g in groups]
    R.update(run_jobs(zs + ft, a.workers))
    if a.only == "transfer":
        print(f"done in {(time.time() - t0) / 60:.0f} min")
        return

    # ---- summary, same shape as train.py (+ skill vs profile, for the site) ----
    folds = []
    for g in groups:
        test = [s for s in real if T.group_of(s) == g]
        train = [s for s in real if T.group_of(s) != g]
        prof = T.fit_profile(train); k = T.fit_powerlaw(train)
        f = {"held_out": g, "n_test": len(test), "n_train": len(train),
             "profile": T.score([T.predict_profile(prof, s) for s in test], test),
             "power_law": T.score([T.predict_powerlaw(k, prof, s) for s in test], test)}
        for cond in ("scratch", "pretrain", "ds_only"):
            f[cond] = [R[f"{cond}|{g}|{s}"] for s in range(a.seeds)]
        folds.append(f)
    M = ["depth", "speed", "tilt", "lean_dir_deg"]
    pts = lambda f: f["n_test"]

    def agg(cond):
        if cond in ("profile", "power_law"):
            vals = [f[cond] for f in folds]
        else:
            vals = [x for f in folds for x in f[cond]]
        return {m: (float(np.nanmean([v[m] for v in vals])), float(np.nanstd([v[m] for v in vals]))) for m in M}

    def pooled(cond):          # weighted by test strokes (big sessions count more), mean over seeds
        out = {}
        for m in M:
            per = [np.nanmean([x[m] for x in f[cond]]) if isinstance(f[cond], list) else f[cond][m] for f in folds]
            out[m] = float(np.average(per, weights=[pts(f) for f in folds]))
        return out
    conds = ["profile", "power_law", "scratch", "pretrain", "ds_only"]
    summary = {k: agg(k) for k in conds}
    weighted = {k: pooled(k) for k in conds}
    # paired: per fold and seed, pretrain - scratch (negative = pre-training lowers the error)
    paired = {}
    for m in ("depth", "speed", "tilt"):
        d = np.array([[f["pretrain"][s][m] - f["scratch"][s][m] for s in range(a.seeds)] for f in folds])
        per_fold = d.mean(1)
        paired[m] = {"mean_diff": float(per_fold.mean()), "folds_better": int((per_fold < 0).sum()),
                     "folds": len(per_fold), "seed_means": [float(x) for x in d.mean(0)]}
    units = {"depth": "mm", "speed": "mm/s", "tilt": "deg", "lean_dir_deg": "deg"}
    print("\nMean absolute error on held-out recorded sessions (mean over folds; lower = better)")
    print(f"{'':16s}" + "".join(f"{k:>12s}" for k in conds))
    for m in M:
        print(f"{m + ' (' + units[m] + ')':16s}" + "".join(f"{summary[k][m][0]:12.2f}" for k in conds))
    print("\npre-training minus scratch, per fold (mean over seeds):")
    for m, p in paired.items():
        print(f"  {m:6s} {p['mean_diff']:+.3f} {units[m]}   better in {p['folds_better']}/{p['folds']} folds"
              f"   per seed {', '.join(f'{x:+.3f}' for x in p['seed_means'])}")
    pre_info = {f"seed{s}": {"n_strokes": R[f"pretrain|{s}"]["n_strokes"],
                             "final_train_loss": R[f"pretrain|{s}"]["curve"]["train_loss"][-1]} for s in range(a.seeds)}
    result = {"config": {k: v for k, v in vars(a).items()}, "differsketching": info, "pretraining": pre_info,
              "n_recorded": len(real), "groups": groups, "sessions": sessions, "summary": summary, "weighted_by_strokes": weighted,
              "paired_pretrain_minus_scratch": paired, "folds": folds,
              "minutes_this_call": round((time.time() - t0) / 60, 1)}
    path = os.path.join(a.cache, "manner_comparison.json")
    json.dump(result, open(path, "w"), indent=1)
    print("wrote", path)


# ------------------------------------------------------- site runs ----
KEYS = {"depth": "depth_mm", "speed": "speed_mm_s", "tilt": "tilt_deg"}


def site_metrics(res, cond):
    """train.py-style results -> the site's run.json metrics (skill vs the 'profile' baseline)."""
    folds = res["folds"]
    mae = lambda f, m: float(np.mean([x[m] for x in f[cond]]))         # mean over seeds
    mm = {KEYS[m]: float(np.mean([mae(f, m) for f in folds])) for m in KEYS}
    mb = {KEYS[m]: float(np.mean([f["profile"][m] for f in folds])) for m in KEYS}
    skill = {k: 1 - mm[k] / mb[k] for k in mm}
    fold_sk = [{"held_out": f["held_out"], "n_test": f["n_test"],
                "skill": {KEYS[m]: 1 - mae(f, m) / f["profile"][m] for m in KEYS}} for f in folds]
    spread = {k: float(np.std([f["skill"][k] for f in fold_sk])) for k in mm}
    return {"test_mae_model": mm, "test_mae_baseline": mb, "skill": skill, "skill_spread": spread,
            "test_mae_power_law": {KEYS[m]: float(np.mean([f["power_law"][m] for f in folds])) for m in KEYS},
            "folds": fold_sk}, float(np.mean(list(skill.values())))


def write_runs(a):
    import torch
    import common as c
    import train as T
    res = json.load(open(os.path.join(a.cache, "manner_comparison.json")))
    order_p = os.path.join(HERE, "..", "ai", "results", "order_eval_differsketching.json")
    order = json.load(open(order_p)) if os.path.exists(order_p) else None
    cfg, info, pr = res["config"], res["differsketching"], res["paired_pretrain_minus_scratch"]
    ng, nseed = len(res["groups"]), cfg["seeds"]
    validation = f"leave-one-session-out ({ng} folds) x {nseed} seeds, scored on recorded Vive strokes only"
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    real = _load_real(cfg["data"], res["sessions"])
    ds_txt = (f"DifferSketching: {info['n_strokes']} strokes from {info['n_sketches']} tablet sketches "
              f"({info['people']} people), {cfg['pre_max_strokes']} used for pre-training")
    fmt = lambda m, u: (f"{m} {pr[m]['mean_diff']:+.2f} {u} (better in {pr[m]['folds_better']}/{pr[m]['folds']} sessions)")
    verdict = "; ".join([fmt("depth", "mm"), fmt("speed", "mm/s"), fmt("tilt", "deg")])
    order_txt = ""
    if order:
        s = order["summary"]
        p = lambda k, q: f"{100 * s[k][q]:.0f}%"
        order_txt = (f" Order model (leave one recorded drawing out, {order['n_recorded_drawings']} drawings): direction right "
                     f"{p('recordings', 'direction_right')} recordings only, {p('differsketching', 'direction_right')} DifferSketching only, "
                     f"{p('both', 'direction_right')} both; next stroke right {p('recordings', 'next_right')} / "
                     f"{p('differsketching', 'next_right')} / {p('both', 'next_right')}.")
    runs = []
    for cond, name, notes in (
            ("scratch", "lstm_loso_recordings_only",
             "Reference for the DifferSketching test: pipeline/train.py exactly as it is (recordings only, "
             f"{cfg['epochs']} epochs, lr {cfg['lr']}), same folds and seeds."),
            ("pretrain", "lstm_differsketching_pretrain",
             f"Pre-trained on DifferSketching ({cfg['pre_epochs']} epochs; depth = per-sketch pressure proxy, "
             f"tilt missing and masked), then fine-tuned on the recordings ({cfg['ft_epochs']} epochs, lr {cfg['ft_lr']}). "
             f"Change vs recordings only, MAE: {verdict}.{order_txt}")):
        metrics, score = site_metrics(res, cond)
        out = os.path.join(cfg["data"], "training", "runs", f"{stamp}_{name}")
        os.makedirs(out, exist_ok=True)
        run = {"name": name, "date": dt.date.today().isoformat(),
               "model": f"BiLSTM 2x{cfg['hidden']} (pipeline/train.py), input shape only",
               "dataset": f"{len(real)} recorded strokes, {ng} sessions" + (f"; {ds_txt}" if cond == "pretrain" else ""),
               "validation": validation, "score": score, "notes": notes,
               "config": {k: cfg[k] for k in ("seeds", "hidden", "epochs", "lr", "ft_epochs", "ft_lr", "pre_epochs",
                                              "pre_lr", "pre_max_strokes")},
               "metrics": metrics}
        if cond == "pretrain":
            run["differsketching"] = {"loader": info, "pretraining": res["pretraining"],
                                      "paired_pretrain_minus_scratch": pr,
                                      "ds_only_no_finetune_mae": {m: res["summary"]["ds_only"][m][0] for m in KEYS}}
            if order:
                run["order_model"] = {"summary": order["summary"], "paired_vs_recordings": order["paired_vs_recordings"],
                                      "n_ds_sketches": order["n_ds_sketches"]}
            # final model for predict.py: pre-trained (seed 0) + fine-tuned on ALL recordings
            pre = torch.load(os.path.join(a.cache, f"pretrain_s0_e{cfg['pre_epochs']}_n{cfg['pre_max_strokes']}.pt"),
                             weights_only=False)
            m, ym, ys, curve = T.train_model(real, cfg["ft_epochs"], cfg["hidden"], cfg["ft_lr"], 0, log_every=5,
                                             init=pre["state_dict"])
            torch.save({"state_dict": m.state_dict(), "y_mean": ym, "y_std": ys, "hidden": cfg["hidden"],
                        "targets": T.TARGETS, "step_mm": c.STEP_MM, "powerlaw_k": T.fit_powerlaw(real),
                        "profile": T.fit_profile(real).tolist(), "pretrained_on": "DifferSketching"},
                       os.path.join(out, "model.pt"))
            run["metrics"].update({"epoch": curve["epoch"], "train_loss": curve["train_loss"]})
        json.dump(run, open(os.path.join(out, "run.json"), "w"), indent=1)
        runs.append(out)
        print("wrote", out)
    return runs


if __name__ == "__main__":
    if "--write-run" in sys.argv:
        sys.argv.remove("--write-run")
        ap = argparse.ArgumentParser()
        ap.add_argument("--cache", default=os.path.join("data", "external", "differsketching", "cache"))
        write_runs(ap.parse_args())
    else:
        main()
