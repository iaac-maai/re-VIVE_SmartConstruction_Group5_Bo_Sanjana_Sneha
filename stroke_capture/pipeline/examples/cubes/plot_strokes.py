"""Plot a strokes JSON: each stroke coloured by drawing order, numbered at its start."""
import json, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
d = json.load(open(sys.argv[1])); S = d["strokes"]
fig, ax = plt.subplots(figsize=(9, 11)); cm = plt.get_cmap("turbo")
for i, s in enumerate(S):
    p = s["pts"]; x = [q[0] for q in p]; y = [q[1] for q in p]
    ax.plot(x, y, color=cm(i / max(1, len(S) - 1)), lw=1.6)
    ax.plot(x[0], y[0], "o", ms=3, color="k"); ax.text(x[0], y[0], str(i), fontsize=6)
ax.set_aspect("equal"); ax.set_title(f"{len(S)} strokes"); fig.savefig(sys.argv[2], dpi=80, bbox_inches="tight")
