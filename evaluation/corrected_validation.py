import json
import statistics
from pathlib import Path

ROOT = Path.home() / "navtune_ws/src/navtune/results"


def load_run(name):
    with open(ROOT / name / "summary.json") as f:
        data = json.load(f)

    errors = [
        r["final_position_error_m"]
        for r in data["results"]
        if r.get("final_position_error_m") is not None
    ]

    return {
        "mean_time": data["summary"]["mean_navigation_time_sec"],
        "success_rate": data["summary"]["success_rate"],
        "recoveries": data["summary"]["total_recoveries"],
        "max_error": max(errors) if errors else None,
    }


def group(prefix):
    return [load_run(f"{prefix}_{i}") for i in range(1, 4)]


def summarize(runs):
    times = [r["mean_time"] for r in runs]
    return {
        "runs": runs,
        "mean_time_sec": statistics.mean(times),
        "std_time_sec": statistics.stdev(times),
        "success_rate_all": all(r["success_rate"] == 1.0 for r in runs),
        "total_recoveries": sum(r["recoveries"] for r in runs),
        "max_position_error_m": max(
            r["max_error"] for r in runs if r["max_error"] is not None
        ),
    }


baseline = summarize(group("corrected_baseline"))
candidate = summarize(group("corrected_candidate"))

improvement = (
    (baseline["mean_time_sec"] - candidate["mean_time_sec"])
    / baseline["mean_time_sec"]
    * 100.0
)

hard_constraints_passed = (
    candidate["success_rate_all"]
    and candidate["total_recoveries"] == 0
)

result = {
    "protocol": {
        "primary_metric": "mean_navigation_time_sec",
        "hard_constraints": [
            "100_percent_navigation_success",
            "zero_recoveries"
        ],
        "quality_metric": "final_position_error_m",
        "nav2_xy_goal_tolerance_reference_m": 0.25
    },
    "baseline": baseline,
    "candidate_max_vel_theta_1_20": candidate,
    "improvement_percent": improvement,
    "hard_constraints_passed": hard_constraints_passed
}

out = Path.home() / "navtune_ws/src/navtune/evaluation/corrected_validation.json"

with open(out, "w") as f:
    json.dump(result, f, indent=2)

print()
print("=" * 60)
print("NAVTUNE CORRECTED REPEATED VALIDATION")
print("=" * 60)

print("\nBASELINE RUNS")
for i, r in enumerate(baseline["runs"], 1):
    print(
        f"Run {i}: {r['mean_time']:.3f} s | "
        f"max error {r['max_error']:.3f} m"
    )

print("\nCANDIDATE RUNS")
for i, r in enumerate(candidate["runs"], 1):
    print(
        f"Run {i}: {r['mean_time']:.3f} s | "
        f"max error {r['max_error']:.3f} m"
    )

print()
print(
    f"Baseline:  {baseline['mean_time_sec']:.3f} "
    f"± {baseline['std_time_sec']:.3f} s"
)

print(
    f"Candidate: {candidate['mean_time_sec']:.3f} "
    f"± {candidate['std_time_sec']:.3f} s"
)

print(f"Improvement: {improvement:.2f}%")
print(f"Success all runs: {candidate['success_rate_all']}")
print(f"Recoveries: {candidate['total_recoveries']}")
print(
    f"Candidate max final error: "
    f"{candidate['max_position_error_m']:.3f} m"
)
print(f"Hard constraints passed: {hard_constraints_passed}")

print(f"\nSaved: {out}")
