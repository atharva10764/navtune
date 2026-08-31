import json
import statistics
from pathlib import Path


RESULTS = (
    Path.home()
    / "navtune_ws"
    / "src"
    / "navtune"
    / "results"
)


def load_run(name):

    path = RESULTS / name / "summary.json"

    with open(path) as f:
        data = json.load(f)

    errors = [
        r["final_position_error_m"]
        for r in data["results"]
        if r.get("final_position_error_m") is not None
    ]

    return {
        "mean_time":
            data["summary"]["mean_navigation_time_sec"],

        "success_rate":
            data["summary"]["success_rate"],

        "recoveries":
            data["summary"]["total_recoveries"],

        "max_error":
            max(errors)
    }


def load_group(prefix):

    return [
        load_run(f"{prefix}_{i}")
        for i in range(1, 4)
    ]


def summarize(runs):

    times = [
        run["mean_time"]
        for run in runs
    ]

    return {
        "runs": runs,

        "mean_time_sec":
            round(statistics.mean(times), 3),

        "std_time_sec":
            round(statistics.stdev(times), 3),

        "min_time_sec":
            min(times),

        "max_time_sec":
            max(times),

        "all_successful":
            all(
                run["success_rate"] == 1.0
                for run in runs
            ),

        "total_recoveries":
            sum(
                run["recoveries"]
                for run in runs
            ),

        "max_position_error_m":
            max(
                run["max_error"]
                for run in runs
            )
    }


baseline = summarize(
    load_group("validation_baseline")
)

navtune = summarize(
    load_group("validation_navtune")
)

improvement = (
    (
        baseline["mean_time_sec"]
        - navtune["mean_time_sec"]
    )
    / baseline["mean_time_sec"]
    * 100
)

constraints_pass = (
    navtune["all_successful"]
    and navtune["total_recoveries"] == 0
    and navtune["max_position_error_m"] <= 0.150
)

result = {
    "baseline": baseline,
    "navtune": navtune,
    "time_improvement_percent":
        round(improvement, 2),
    "constraints_pass":
        constraints_pass
}

output_file = (
    Path.home()
    / "navtune_ws"
    / "src"
    / "navtune"
    / "evaluation"
    / "final_validation.json"
)

with open(output_file, "w") as f:
    json.dump(result, f, indent=2)

print()
print("=" * 60)
print("NAVTUNE FINAL REPEATED VALIDATION")
print("=" * 60)

print()
print("BASELINE RUNS")

for i, run in enumerate(
    baseline["runs"],
    start=1
):
    print(
        f"Run {i}: "
        f"{run['mean_time']:.3f} s"
    )

print()
print("NAVTUNE RUNS")

for i, run in enumerate(
    navtune["runs"],
    start=1
):
    print(
        f"Run {i}: "
        f"{run['mean_time']:.3f} s"
    )

print()

print(
    f"Baseline: "
    f"{baseline['mean_time_sec']:.3f} "
    f"± {baseline['std_time_sec']:.3f} s"
)

print(
    f"NavTune:  "
    f"{navtune['mean_time_sec']:.3f} "
    f"± {navtune['std_time_sec']:.3f} s"
)

print(
    f"Measured improvement: "
    f"{improvement:.2f}%"
)

print(
    f"NavTune max position error: "
    f"{navtune['max_position_error_m']:.3f} m"
)

print(
    f"NavTune total recoveries: "
    f"{navtune['total_recoveries']}"
)

print(
    f"Constraints passed: "
    f"{constraints_pass}"
)

print()
print(f"Saved: {output_file}")
