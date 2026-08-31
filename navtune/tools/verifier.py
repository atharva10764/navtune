import json
import sys
from pathlib import Path


PROJECT_ROOT = Path.home() / "navtune_ws" / "src" / "navtune"

BASELINE = PROJECT_ROOT / "results" / "baseline" / "FROZEN_BASELINE.json"


def load_json(path):
    with open(path) as f:
        return json.load(f)


def main():

    if len(sys.argv) != 2:
        print(
            "Usage: verifier <experiment_summary.json>"
        )
        sys.exit(1)

    experiment_path = Path(sys.argv[1])

    baseline = load_json(BASELINE)
    experiment = load_json(experiment_path)

    b = baseline["summary"]
    e = experiment["summary"]

    baseline_time = b["mean_navigation_time_sec"]
    experiment_time = e["mean_navigation_time_sec"]

    improvement = (
        (baseline_time - experiment_time)
        / baseline_time
        * 100.0
    )

    violations = []

    # Hard constraint 1
    if e["success_rate"] < 1.0:
        violations.append(
            f"Success rate dropped to "
            f"{e['success_rate'] * 100:.1f}%"
        )

    # Hard constraint 2
    if e["total_recoveries"] > 0:
        violations.append(
            f"Recoveries increased to "
            f"{e['total_recoveries']}"
        )

    # Hard constraint 3
    for result in experiment["results"]:

        error = result.get(
            "final_position_error_m"
        )

        if (
            error is not None
            and error > 0.15
        ):
            violations.append(
                f"{result['scenario']} position "
                f"error {error:.3f} m > 0.150 m"
            )

    accepted = (
        len(violations) == 0
        and experiment_time < baseline_time
    )

    print()
    print("NAVTUNE EXPERIMENT VERIFIER")
    print("=" * 55)

    print(
        f"Baseline mean time:   "
        f"{baseline_time:.3f} s"
    )

    print(
        f"Experiment mean time: "
        f"{experiment_time:.3f} s"
    )

    print(
        f"Time improvement:     "
        f"{improvement:.2f}%"
    )

    print()

    if accepted:

        print("DECISION: KEEP")

        print(
            "Experiment improves the primary metric "
            "without violating constraints."
        )

    else:

        print("DECISION: REJECT / ROLLBACK")

        if violations:
            print("\nConstraint violations:")

            for violation in violations:
                print(f"- {violation}")

        if experiment_time >= baseline_time:
            print(
                "- Primary metric did not improve."
            )

    print("=" * 55)


if __name__ == "__main__":
    main()
