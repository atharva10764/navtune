# NavTune Reproduction Guide

This guide reproduces the ROS 2 / Gazebo benchmark and the recorded NavTune evaluation workflow.

## Requirements

Tested with:

- Ubuntu
- ROS 2 Humble
- Gazebo Classic 11
- TurtleBot3 Burger
- Nav2
- Python 3.10

The agent components also require:

- `curl`
- a Groq API key available as `GROQ_API_KEY`

## Build

From the workspace root:

```bash
cd $HOME/navtune_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select navtune
source install/setup.bash
```

Set the TurtleBot3 model:

```bash
export TURTLEBOT3_MODEL=burger
```

For agent execution:

```bash
export GROQ_API_KEY=<your-key>
```

Do not commit API keys or other credentials.

---

## Start Gazebo

Terminal 1:

```bash
source /opt/ros/humble/setup.bash
source $HOME/navtune_ws/install/setup.bash
export TURTLEBOT3_MODEL=burger

ros2 launch turtlebot3_gazebo turtlebot3_world.launch.py
```

---

## Start Nav2

Terminal 2:

```bash
source /opt/ros/humble/setup.bash
source $HOME/navtune_ws/install/setup.bash
export TURTLEBOT3_MODEL=burger

ros2 launch turtlebot3_navigation2 navigation2.launch.py use_sim_time:=True map:=/opt/ros/humble/share/turtlebot3_navigation2/map/map.yaml params_file:=$HOME/navtune_ws/src/navtune/config/baseline_nav2.yaml
```

Using `$HOME` rather than `~` in the `params_file` launch argument avoids passing a literal tilde to the ROS launch system.

Verify the main Nav2 lifecycle nodes:

```bash
ros2 lifecycle get /controller_server
ros2 lifecycle get /planner_server
ros2 lifecycle get /bt_navigator
```

All should report `active`.

Set the initial pose in RViz if required by the local Nav2 setup.

---

## Run the Baseline Benchmark

Set the baseline controller values:

```bash
ros2 param set /controller_server FollowPath.max_vel_x 0.22
ros2 param set /controller_server FollowPath.max_speed_xy 0.22
ros2 param set /controller_server FollowPath.max_vel_theta 1.0
```

Run the four-scenario benchmark:

```bash
cd $HOME/navtune_ws

NAVTUNE_RUN_LABEL=my_baseline ros2 run navtune benchmark_runner --ros-args -p use_sim_time:=true
```

Results are written to:

```text
$HOME/navtune_ws/src/navtune/results/my_baseline/
```

The summary includes:

- scenario status
- navigation time
- path length
- recoveries
- final position error
- aggregate success rate
- aggregate mean navigation time

---

## Run the Tuning Agent

```bash
cd $HOME/navtune_ws
ros2 run navtune tuning_agent
```

The agent reads the stored baseline, optimization bounds, experiment history, and Verification Agent feedback.

It produces a structured proposal containing:

- hypothesis
- selected optimization dimension
- current value
- proposed value
- expected effect
- evidence used

The proposal is stored under:

```text
$HOME/navtune_ws/src/navtune/trajectories/
```

---

## Apply a Recorded Proposal

NavTune does not give the model unrestricted ROS access.

The controlled parameter tool validates the requested value against the configured search bounds before applying the associated ROS parameter update:

```bash
ros2 run navtune apply_proposal
```

The exact ROS calls and their results are stored in a tool trace under:

```text
trajectories/
```

---

## Deterministic Verification

For a recorded experiment:

```bash
ros2 run navtune verifier $HOME/navtune_ws/src/navtune/results/<experiment>/summary.json
```

The deterministic verifier compares the candidate with the frozen baseline and owns the numerical acceptance decision for that experiment.

---

## Verification / Critic Agent

Example for Experiment 005:

```bash
ros2 run navtune verifier_agent 5
```

The Verification Agent receives:

- the measured experiment result,
- the recorded ROS tool trace,
- the deterministic verification result.

It interprets the evidence and recommends a direction for future tuning, but it does not override deterministic measurements.

---

## Final Tested Configuration

The final tested controller configuration is:

```text
FollowPath.max_vel_x      = 0.22
FollowPath.max_speed_xy   = 0.22
FollowPath.max_vel_theta  = 1.20
```

It is also stored in:

```text
config/navtune_final.yaml
```

---

## Reproduce the Final Comparison

### Baseline

```bash
ros2 param set /controller_server FollowPath.max_vel_x 0.22
ros2 param set /controller_server FollowPath.max_speed_xy 0.22
ros2 param set /controller_server FollowPath.max_vel_theta 1.0
```

Run the same four-scenario benchmark three times using distinct `NAVTUNE_RUN_LABEL` values.

### Candidate

```bash
ros2 param set /controller_server FollowPath.max_vel_x 0.22
ros2 param set /controller_server FollowPath.max_speed_xy 0.22
ros2 param set /controller_server FollowPath.max_vel_theta 1.20
```

Run the identical four-scenario benchmark three times.

The recorded repeated-evaluation directories in this repository use:

```text
corrected_baseline_1
corrected_baseline_2
corrected_baseline_3

corrected_candidate_1
corrected_candidate_2
corrected_candidate_3
```

Calculate the recorded comparison:

```bash
cd $HOME/navtune_ws/src/navtune
python3 evaluation/corrected_validation.py
```

Recorded result:

```text
Baseline:  17.800 ± 0.527 s
Candidate: 17.433 ± 0.977 s
Improvement: 2.06%
Success all runs: True
Recoveries: 0
Candidate max final error: 0.242 m
Hard constraints passed: True
```

Exact simulation timing can vary between hosts and runs.

---

## Nav2 Goal-Checker Reference

The evaluation correction was based on the running controller configuration:

```bash
ros2 param get /controller_server goal_checker_plugins
ros2 param get /controller_server general_goal_checker.plugin
ros2 param get /controller_server general_goal_checker.xy_goal_tolerance
ros2 param get /controller_server general_goal_checker.yaw_goal_tolerance
ros2 param get /controller_server general_goal_checker.stateful
```

Recorded values:

```text
goal_checker_plugins:
['general_goal_checker']

plugin:
nav2_controller::SimpleGoalChecker

xy_goal_tolerance:
0.25

yaw_goal_tolerance:
0.25

stateful:
True
```

---

## Result Artifacts

- `results/` — individual benchmark outputs
- `trajectories/` — Tuning Agent proposals, ROS tool traces, and Verification Agent feedback
- `evaluation/corrected_validation.json` — final repeated comparison
- `evaluation/final_decision.json` — selected final configuration
- `evaluation/final_comparison.png` — result visualization
- `docs/EXPERIMENT_LOG.md` — complete engineering experiment history
