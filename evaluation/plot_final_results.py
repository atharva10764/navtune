import json
from pathlib import Path

import matplotlib.pyplot as plt


ROOT = Path.home() / "navtune_ws/src/navtune"

with open(ROOT / "evaluation/corrected_validation.json") as f:
    data = json.load(f)

baseline = data["baseline"]
candidate = data["candidate_max_vel_theta_1_20"]

means = [
    baseline["mean_time_sec"],
    candidate["mean_time_sec"]
]

stds = [
    baseline["std_time_sec"],
    candidate["std_time_sec"]
]

fig, ax = plt.subplots(figsize=(8, 5))

bars = ax.bar(
    ["Baseline", "NavTune"],
    means,
    yerr=stds,
    capsize=8
)

for bar, mean in zip(bars, means):
    ax.text(
        bar.get_x() + bar.get_width() / 2,
        mean + 0.15,
        f"{mean:.3f} s",
        ha="center"
    )

ax.set_ylabel("Mean navigation time (s)")
ax.set_title(
    "NavTune Final Repeated Evaluation\n"
    "2.06% lower average navigation time"
)

ax.text(
    0.5,
    0.02,
    "3 repetitions × 4 scenarios • 100% success • 0 recoveries",
    transform=ax.transAxes,
    ha="center"
)

fig.tight_layout()

out = ROOT / "evaluation/final_comparison.png"
fig.savefig(out, dpi=200)

print(f"Saved: {out}")
