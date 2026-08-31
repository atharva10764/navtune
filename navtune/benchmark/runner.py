import json
import math
import time
from pathlib import Path

import rclpy
from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import Odometry
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult


class BenchmarkNavigator(BasicNavigator):

    def __init__(self):
        super().__init__()

        self.latest_odom = None
        self.path_length = 0.0
        self.previous_xy = None

        self.create_subscription(
            Odometry,
            '/odom',
            self.odom_callback,
            20
        )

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

    def make_pose(self, x, y, yaw=0.0):
        pose = PoseStamped()
        pose.header.frame_id = 'map'
        pose.header.stamp = self.get_clock().now().to_msg()

        pose.pose.position.x = float(x)
        pose.pose.position.y = float(y)

        pose.pose.orientation.z = math.sin(yaw / 2.0)
        pose.pose.orientation.w = math.cos(yaw / 2.0)

        return pose

    def reset_metrics(self):
        self.path_length = 0.0
        self.previous_xy = None


def task_status(result):
    if result == TaskResult.SUCCEEDED:
        return "SUCCESS"
    elif result == TaskResult.CANCELED:
        return "CANCELED"
    else:
        return "FAILED"


def wait_for_task(navigator, show_feedback=True):

    latest_feedback = None

    while not navigator.isTaskComplete():

        feedback = navigator.getFeedback()

        if feedback:
            latest_feedback = feedback

            if show_feedback:
                print(
                    f"\rDistance remaining: "
                    f"{feedback.distance_remaining:.2f} m",
                    end="",
                    flush=True
                )

        time.sleep(0.1)

    if show_feedback:
        print()

    return navigator.getResult(), latest_feedback


def main():

    rclpy.init()

    navigator = BenchmarkNavigator()

    print()
    print("NAVTUNE BENCHMARK")
    print("=" * 50)

    print("Waiting for Nav2...")
    navigator.waitUntilNav2Active()

    # --------------------------------------------------
    # Scenario 01
    # --------------------------------------------------

    start = navigator.make_pose(
        -1.7719966969271363,
        0.7992457852084897,
        0.0
    )

    goal = navigator.make_pose(
        -1.66058349609375,
        -1.0711586475372314,
        0.0
    )

    print("\nSCENARIO 01: Basic point-to-point navigation")
    print("Start: (-1.772, 0.799)")
    print("Goal:  (-1.661, -1.071)")

    # --------------------------------------------------
    # Reposition robot to fixed benchmark start
    # Not included in measured performance.
    # --------------------------------------------------

    print("\nRepositioning robot to benchmark start...")

    navigator.goToPose(start)

    reposition_result, _ = wait_for_task(
        navigator,
        show_feedback=False
    )

    if reposition_result != TaskResult.SUCCEEDED:
        print("ERROR: Could not reach benchmark start pose.")
        navigator.destroyNode()
        rclpy.shutdown()
        return

    print("Start pose reached.")

    # Let localization/controller settle
    time.sleep(1.0)

    print("Clearing Nav2 costmaps...")
    navigator.clearAllCostmaps()

    time.sleep(1.0)

    # --------------------------------------------------
    # Begin measured benchmark
    # --------------------------------------------------

    navigator.reset_metrics()

    start_time_ns = navigator.get_clock().now().nanoseconds

    print("\nRunning measured navigation trial...")

    navigator.goToPose(goal)

    result, feedback = wait_for_task(
        navigator,
        show_feedback=True
    )

    end_time_ns = navigator.get_clock().now().nanoseconds

    navigation_time = (
        end_time_ns - start_time_ns
    ) / 1e9

    status = task_status(result)

    recoveries = 0

    if feedback:
        recoveries = int(feedback.number_of_recoveries)

        final_x = feedback.current_pose.pose.position.x
        final_y = feedback.current_pose.pose.position.y

        final_error = math.hypot(
            final_x - goal.pose.position.x,
            final_y - goal.pose.position.y
        )
    else:
        final_x = None
        final_y = None
        final_error = None

    result_data = {
        "scenario": "S01",
        "name": "basic_point_to_point",
        "status": status,
        "navigation_time_sec": round(navigation_time, 3),
        "path_length_m": round(navigator.path_length, 3),
        "recoveries": recoveries,
        "final_position_error_m": (
            round(final_error, 3)
            if final_error is not None
            else None
        ),
        "start": {
            "x": -1.7719966969271363,
            "y": 0.7992457852084897
        },
        "goal": {
            "x": -1.66058349609375,
            "y": -1.0711586475372314
        }
    }

    print()
    print("=" * 50)
    print("RESULT")
    print("=" * 50)

    print(f"Status:               {status}")
    print(f"Navigation time:      {navigation_time:.2f} s")
    print(f"Path length:          {navigator.path_length:.2f} m")
    print(f"Recoveries:           {recoveries}")

    if final_error is not None:
        print(
            f"Final position error: {final_error:.3f} m"
        )

    # --------------------------------------------------
    # Save evidence
    # --------------------------------------------------

    output_dir = (
        Path.home()
        / "navtune_ws"
        / "src"
        / "navtune"
        / "results"
        / "baseline"
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    output_file = output_dir / "scenario_01.json"

    with open(output_file, "w") as f:
        json.dump(
            result_data,
            f,
            indent=2
        )

    print()
    print(f"Saved: {output_file}")

    navigator.destroyNode()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
