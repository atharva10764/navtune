import json
import math
import os
import time
from pathlib import Path

import rclpy
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped
from nav_msgs.msg import Odometry
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult


PROJECT_ROOT = Path.home() / "navtune_ws" / "src" / "navtune"

SCENARIO_FILE = PROJECT_ROOT / "scenarios" / "benchmark.json"

RUN_LABEL = os.environ.get("NAVTUNE_RUN_LABEL", "baseline")
OUTPUT_DIR = PROJECT_ROOT / "results" / RUN_LABEL


class BenchmarkNavigator(BasicNavigator):

    def __init__(self):
        super().__init__()

        self.latest_odom = None
        self.latest_amcl = None
        self.path_length = 0.0
        self.previous_xy = None

        self.create_subscription(
            Odometry,
            "/odom",
            self.odom_callback,
            20
        )

        self.create_subscription(
            PoseWithCovarianceStamped,
            "/amcl_pose",
            self.amcl_callback,
            10
        )

    def amcl_callback(self, msg):
        self.latest_amcl = msg

    def odom_callback(self, msg):

        self.latest_odom = msg

        x = msg.pose.pose.position.x
        y = msg.pose.pose.position.y

        if self.previous_xy is not None:

            dx = x - self.previous_xy[0]
            dy = y - self.previous_xy[1]

            step = math.hypot(dx, dy)

            # Reject unrealistic odometry jumps
            if step < 0.25:
                self.path_length += step

        self.previous_xy = (x, y)

    def make_pose(self, values):

        x, y, yaw = values

        pose = PoseStamped()

        pose.header.frame_id = "map"
        pose.header.stamp = self.get_clock().now().to_msg()

        pose.pose.position.x = float(x)
        pose.pose.position.y = float(y)

        pose.pose.orientation.z = math.sin(yaw / 2.0)
        pose.pose.orientation.w = math.cos(yaw / 2.0)

        return pose

    def reset_metrics(self):

        self.path_length = 0.0
        self.previous_xy = None


def status_string(result):

    if result == TaskResult.SUCCEEDED:
        return "SUCCESS"

    if result == TaskResult.CANCELED:
        return "CANCELED"

    return "FAILED"


def wait_for_navigation(
    navigator,
    show_feedback=True,
    timeout_sec=90.0
):

    start_ns = navigator.get_clock().now().nanoseconds

    latest_feedback = None

    while not navigator.isTaskComplete():

        feedback = navigator.getFeedback()

        if feedback:

            latest_feedback = feedback

            if show_feedback:

                print(
                    f"\rRemaining: "
                    f"{feedback.distance_remaining:.2f} m | "
                    f"Recoveries: "
                    f"{feedback.number_of_recoveries}",
                    end="",
                    flush=True
                )

        now_ns = navigator.get_clock().now().nanoseconds

        elapsed = (now_ns - start_ns) / 1e9

        if elapsed > timeout_sec:

            print("\nTimeout reached. Canceling task.")

            navigator.cancelTask()

            time.sleep(0.5)

            break

        time.sleep(0.1)

    if show_feedback:
        print()

    return navigator.getResult(), latest_feedback


def reposition_robot(navigator, start_pose):

    navigator.goToPose(start_pose)

    result, _ = wait_for_navigation(
        navigator,
        show_feedback=False,
        timeout_sec=120.0
    )

    return result == TaskResult.SUCCEEDED


def run_scenario(navigator, scenario):

    scenario_id = scenario["id"]
    name = scenario["name"]

    start_pose = navigator.make_pose(
        scenario["start"]
    )

    goal_pose = navigator.make_pose(
        scenario["goal"]
    )

    print()
    print("=" * 60)
    print(f"{scenario_id}: {name}")
    print("=" * 60)

    print("Repositioning to fixed start pose...")

    if not reposition_robot(
        navigator,
        start_pose
    ):

        print("FAILED TO REPOSITION")

        return {
            "scenario": scenario_id,
            "name": name,
            "status": "SETUP_FAILED"
        }

    print("Start pose reached.")

    time.sleep(1.0)

    navigator.clearAllCostmaps()

    time.sleep(1.0)

    navigator.reset_metrics()

    start_ns = navigator.get_clock().now().nanoseconds

    print("Running measured navigation trial...")

    navigator.goToPose(goal_pose)

    result, feedback = wait_for_navigation(
        navigator,
        show_feedback=True,
        timeout_sec=90.0
    )

    end_ns = navigator.get_clock().now().nanoseconds

    nav_time = (
        end_ns - start_ns
    ) / 1e9

    status = status_string(result)

    recoveries = 0
    final_error = None

    if feedback:
        recoveries = int(
            feedback.number_of_recoveries
        )

    # Allow AMCL to publish the settled final pose
    for _ in range(10):
        rclpy.spin_once(
            navigator,
            timeout_sec=0.05
        )

    if navigator.latest_amcl is not None:

        final_x = (
            navigator.latest_amcl
            .pose.pose.position.x
        )

        final_y = (
            navigator.latest_amcl
            .pose.pose.position.y
        )

        goal_x = scenario["goal"][0]
        goal_y = scenario["goal"][1]

        final_error = math.hypot(
            final_x - goal_x,
            final_y - goal_y
        )

    data = {
        "scenario": scenario_id,
        "name": name,
        "status": status,
        "navigation_time_sec": round(nav_time, 3),
        "path_length_m": round(
            navigator.path_length,
            3
        ),
        "recoveries": recoveries,
        "final_position_error_m": (
            round(final_error, 3)
            if final_error is not None
            else None
        ),
        "start": {
            "x": scenario["start"][0],
            "y": scenario["start"][1]
        },
        "goal": {
            "x": scenario["goal"][0],
            "y": scenario["goal"][1]
        }
    }

    print()
    print(f"Status:         {status}")
    print(f"Time:           {nav_time:.2f} s")
    print(
        f"Path length:    "
        f"{navigator.path_length:.2f} m"
    )
    print(f"Recoveries:     {recoveries}")

    if final_error is not None:

        print(
            f"Position error: "
            f"{final_error:.3f} m"
        )

    return data


def calculate_summary(results):

    valid = [
        r for r in results
        if r["status"] != "SETUP_FAILED"
    ]

    successes = [
        r for r in valid
        if r["status"] == "SUCCESS"
    ]

    success_rate = (
        len(successes) / len(valid)
        if valid
        else 0.0
    )

    if successes:

        mean_time = sum(
            r["navigation_time_sec"]
            for r in successes
        ) / len(successes)

        mean_path = sum(
            r["path_length_m"]
            for r in successes
        ) / len(successes)

    else:

        mean_time = None
        mean_path = None

    total_recoveries = sum(
        r.get("recoveries", 0)
        for r in valid
    )

    return {
        "total_scenarios": len(results),
        "valid_scenarios": len(valid),
        "successful_scenarios": len(successes),
        "success_rate": round(
            success_rate,
            3
        ),
        "mean_navigation_time_sec": (
            round(mean_time, 3)
            if mean_time is not None
            else None
        ),
        "mean_path_length_m": (
            round(mean_path, 3)
            if mean_path is not None
            else None
        ),
        "total_recoveries": total_recoveries
    }


def main():

    rclpy.init()

    navigator = BenchmarkNavigator()

    print()
    print(f"NAVTUNE BENCHMARK: {RUN_LABEL}")
    print("=" * 60)

    print("Waiting for Nav2...")

    navigator.waitUntilNav2Active()

    with open(SCENARIO_FILE) as f:
        scenario_data = json.load(f)

    scenarios = scenario_data["scenarios"]

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    results = []

    for scenario in scenarios:

        result = run_scenario(
            navigator,
            scenario
        )

        results.append(result)

        individual_file = (
            OUTPUT_DIR
            / f"{scenario['id'].lower()}.json"
        )

        with open(
            individual_file,
            "w"
        ) as f:

            json.dump(
                result,
                f,
                indent=2
            )

    summary = calculate_summary(results)

    complete_output = {
        "benchmark": f"navtune_{RUN_LABEL}",
        "results": results,
        "summary": summary
    }

    summary_file = (
        OUTPUT_DIR
        / "summary.json"
    )

    with open(
        summary_file,
        "w"
    ) as f:

        json.dump(
            complete_output,
            f,
            indent=2
        )

    print()
    print("=" * 60)
    print(f"NAVTUNE SUMMARY: {RUN_LABEL}")
    print("=" * 60)

    for result in results:

        print(
            f"{result['scenario']:4} "
            f"{result['status']:12} "
            f"{result.get('navigation_time_sec', '-')} s "
            f"{result.get('path_length_m', '-')} m "
            f"recoveries="
            f"{result.get('recoveries', '-')}"
        )

    print("-" * 60)

    print(
        f"Success rate:       "
        f"{summary['success_rate'] * 100:.1f}%"
    )

    print(
        f"Mean nav time:      "
        f"{summary['mean_navigation_time_sec']} s"
    )

    print(
        f"Mean path length:   "
        f"{summary['mean_path_length_m']} m"
    )

    print(
        f"Total recoveries:   "
        f"{summary['total_recoveries']}"
    )

    print()
    print(
        f"Results saved to:"
        f"\n{summary_file}"
    )

    navigator.destroyNode()

    rclpy.shutdown()


if __name__ == "__main__":
    main()
