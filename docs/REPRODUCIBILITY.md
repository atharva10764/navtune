# NavTune Reproduction Guide

## Requirements

Tested with:

- Ubuntu
- ROS 2 Humble
- Gazebo Classic 11
- TurtleBot3 Burger
- Nav2
- Python 3.10

## Environment

```bash
source /opt/ros/humble/setup.bash
source ~/navtune_ws/install/setup.bash
export TURTLEBOT3_MODEL=burger
```

For agent execution:

```bash
export GROQ_API_KEY=<your-key>
```

Do not commit the API key.

## Build

```bash
cd ~/navtune_ws
colcon build --packages-select navtune
source /opt/ros/humble/setup.bash
source install/setup.bash
```

## Start Gazebo

```bash
export TURTLEBOT3_MODEL=burger

ros2 launch turtlebot3_gazebo \
turtlebot3_world.launch.py
```

## Start Nav2

```bash
export TURTLEBOT3_MODEL=burger

ros2 launch turtlebot3_navigation2 navigation2.launch.py \
use_sim_time:=True \
map:=/opt/ros/humble/share/turtlebot3_navigation2/map/map.yaml \
params_file:=~/navtune_ws/src/navtune/config/baseline_nav2.yaml
```

Verify:

```bash
ros2 lifecycle get /controller_server
ros2 lifecycle get /planner_server
ros2 lifecycle get /bt_navigator
```

All should report `active`.

## Baseline Configuration

```bash
ros2 param set /controller_server FollowPath.max_vel_x 0.22
ros2 param set /controller_server FollowPath.max_speed_xy 0.22
ros2 param set /controller_server FollowPath.max_vel_theta 1.0
```

Run:

```bash
NAVTUNE_RUN_LABEL=my_baseline \
ros2 run navtune benchmark_runner \
--ros-args -p use_sim_time:=true
```

## Tuning Agent

```bash
ros2 run navtune tuning_agent
```

The agent creates a structured proposal under:

```text
trajectories/
```

## Controlled ROS Tool

```bash
ros2 run navtune apply_proposal
```

The tool validates the proposal against the predefined parameter bounds before changing Nav2.

## Deterministic Verifier

```bash
ros2 run navtune verifier \
~/navtune_ws/src/navtune/results/<experiment>/summary.json
```

## Verification Agent

Example:

```bash
ros2 run navtune verifier_agent 5
```

The deterministic evaluator owns the authoritative decision. The LLM interprets the measured evidence but cannot override it.

## Final NavTune Configuration

```text
FollowPath.max_vel_x      = 0.22
FollowPath.max_speed_xy   = 0.22
FollowPath.max_vel_theta  = 1.20
```

## Recorded Final Evaluation

Baseline:

```text
17.800 ± 0.527 s
```

NavTune:

```text
17.433 ± 0.977 s
```

Observed average navigation-time reduction:

```text
2.06%
```

Evaluation contained:

- 3 complete repetitions per configuration
- 4 scenarios per repetition
- 12 scenario executions per configuration
- 100% navigation success
- 0 recoveries

Final position error is reported as a quality metric using the settled AMCL pose.

The deployed Nav2 goal checker uses:

```text
general_goal_checker.xy_goal_tolerance = 0.25
general_goal_checker.yaw_goal_tolerance = 0.25
general_goal_checker.stateful = True
```

Exact simulation timings may vary. Re-run the benchmark rather than expecting identical timing values.
