import json
import subprocess
from pathlib import Path


PROJECT_ROOT = Path.home() / "navtune_ws" / "src" / "navtune"

PROPOSAL_FILE = (
    PROJECT_ROOT
    / "trajectories"
    / "tuning_agent_proposal_005.json"
)

OPTIMIZATION_FILE = (
    PROJECT_ROOT
    / "config"
    / "optimization.json"
)

TRACE_FILE = (
    PROJECT_ROOT
    / "trajectories"
    / "experiment_005_tool_trace.json"
)


def load_json(path):
    with open(path) as f:
        return json.load(f)


def set_ros_parameter(name, value):

    command = [
        "ros2",
        "param",
        "set",
        "/controller_server",
        name,
        str(value)
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True
    )

    return {
        "command": " ".join(command),
        "returncode": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip()
    }


def main():

    proposal_data = load_json(PROPOSAL_FILE)
    optimization = load_json(OPTIMIZATION_FILE)

    proposal = proposal_data["proposal"]

    parameter = proposal["parameter"]
    proposed_value = float(
        proposal["proposed_value"]
    )

    allowed = optimization["parameters"]

    if parameter not in allowed:
        raise RuntimeError(
            f"Unsupported parameter: {parameter}"
        )

    bounds = allowed[parameter]

    if not (
        bounds["min"]
        <= proposed_value
        <= bounds["max"]
    ):
        raise RuntimeError(
            f"Value {proposed_value} outside "
            f"safe range "
            f"{bounds['min']}–{bounds['max']}"
        )

    print()
    print("NAVTUNE CONTROLLED PARAMETER TOOL")
    print("=" * 60)

    print(
        f"Agent request: {parameter} "
        f"→ {proposed_value}"
    )

    results = []

    if parameter == "linear_speed_cap":

        for ros_parameter in [
            "FollowPath.max_vel_x",
            "FollowPath.max_speed_xy"
        ]:
            results.append(
                set_ros_parameter(
                    ros_parameter,
                    proposed_value
                )
            )

    elif parameter == "max_vel_theta":

        results.append(
            set_ros_parameter(
                "FollowPath.max_vel_theta",
                proposed_value
            )
        )

    else:
        raise RuntimeError(
            f"No tool mapping for {parameter}"
        )

    success = all(
        r["returncode"] == 0
        and "successful" in r["stdout"].lower()
        for r in results
    )

    trace = {
        "experiment": 5,
        "source_agent_trajectory":
            str(PROPOSAL_FILE),
        "parameter": parameter,
        "requested_value": proposed_value,
        "bounds": {
            "min": bounds["min"],
            "max": bounds["max"]
        },
        "tool_results": results,
        "success": success
    }

    with open(TRACE_FILE, "w") as f:
        json.dump(
            trace,
            f,
            indent=2
        )

    for result in results:
        print()
        print(result["command"])
        print(result["stdout"])

        if result["stderr"]:
            print(result["stderr"])

    print()
    print(
        "TOOL RESULT:",
        "SUCCESS" if success else "FAILED"
    )

    print(f"Trace saved: {TRACE_FILE}")

    if not success:
        raise RuntimeError(
            "Parameter application failed"
        )


if __name__ == "__main__":
    main()
