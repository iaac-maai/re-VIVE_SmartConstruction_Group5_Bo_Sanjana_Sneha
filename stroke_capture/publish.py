"""Add new recordings to the database and push them to GitHub in one step.

    python publish.py              # or double-click save_and_push.bat
    python publish.py --no-push    # everything except the push

1. pulls teammates' new data
2. stroke_db add --all, viewer, export (rebuilds from ALL sessions)
3. commits stroke_capture/data and pushes
If someone pushed in the meantime, it takes their data, rebuilds the
database from both sets of sessions and retries, so the binary
strokes.db never needs a merge.
"""
import argparse
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
GENERATED = ["stroke_capture/data/strokes.db", "stroke_capture/data/stroke_viewer.html",
             "stroke_capture/data/strokes.csv", "stroke_capture/data/sessions.csv",
             "stroke_capture/data/dataset"]
GIT = shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"


def git(*args, check=True):
    r = subprocess.run([GIT, *args], cwd=REPO, text=True, capture_output=True)
    if check and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed:\n{r.stdout}{r.stderr}")
    return r


def rebuild():
    sys.path.insert(0, HERE)
    import stroke_db
    stroke_db.rebuild_all()
    stroke_db.cmd_stats(SimpleNamespace())
    stroke_db.cmd_viewer(SimpleNamespace(no_open=True))
    try:
        stroke_db.cmd_export(SimpleNamespace(points=64, quality=["ok"]))
    except SystemExit as e:
        print(e)


def commit():
    git("add", "stroke_capture/data")
    changed = git("diff", "--cached", "--name-only").stdout.split()
    if not any("/data/sessions/" in p or "/data/training/" in p for p in changed):
        git("reset", "-q")                              # only regenerated files differ
        git("checkout", "--", *GENERATED, check=False)
        return False
    new = [l[2:].split("/")[3] for l in git("diff", "--cached", "--name-status").stdout.splitlines()
           if l.startswith("A") and "/data/sessions/" in l and l.endswith("strokes.png")]
    runs = sorted({p.split("/")[4] for p in changed if "/data/training/runs/" in p and p.count("/") > 4})
    msg = ("Add recorded sessions " + ", ".join(sorted(set(new)))) if new else (
        "Add training run " + ", ".join(runs) if runs else "Update stroke database")
    git("commit", "-q", "-m", msg)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-push", action="store_true")
    a = ap.parse_args()
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    print(f"repo {REPO} on branch {branch}")

    git("checkout", "--", *GENERATED, check=False)     # generated files: always rebuilt
    r = git("pull", "--ff-only", check=False)
    if r.returncode != 0:
        print("pull failed (offline?), continuing with local data:\n" + r.stderr.strip())
    rebuild()
    if not commit():
        print("Nothing new to save.")
        return
    if a.no_push:
        print("Committed locally (not pushed).")
        return
    for attempt in range(3):
        r = git("push", "origin", branch, check=False)
        if r.returncode == 0:
            print(f"Pushed to {branch}.")
            return
        if "rejected" not in r.stderr and "fetch first" not in r.stderr:
            raise SystemExit("push failed:\n" + r.stderr)
        print("Someone pushed first: merging their sessions and rebuilding...")
        git("fetch", "origin", branch)
        git("reset", "--mixed", f"origin/{branch}")   # keep our new session files on disk
        git("checkout", f"origin/{branch}", "--", *GENERATED, "stroke_capture/data/sessions", check=False)
        rebuild()
        commit()
    raise SystemExit("push still rejected after 3 tries; run again.")


if __name__ == "__main__":
    main()
