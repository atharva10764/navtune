# NavTune Experiment Log

This document records the main engineering iterations that shaped NavTune, including rejected candidates, agent-selected experiments, validation failures, and evaluator corrections.

## Stage 0 — Deterministic Benchmark Infrastructure

### Goal
Create a repeatable ROS 2 Nav2 simulation benchmark before introducing agents.

### Motivation
The tuning agent needs objective and reproducible evidence for every parameter change. Without a fixed benchmark, improvements cannot be measured fairly.

### Environment
- ROS 2 Humble
- Gazebo Classic 11
- TurtleBot3 Burger
- Nav2
- Python 3.10

### Decision
Establish the baseline simulation and automated evaluation pipeline before implementing the agent workflow.

---

## Stage 1 — Programmatic Nav2 Control Verified

### Change
Replaced manual RViz-only navigation with direct use of the ROS 2 `NavigateToPose` action.

### Evidence
A programmatically issued navigation goal completed successfully in Gazebo.

Observed trial:
- result: SUCCEEDED
- navigation time: approximately 14.3 seconds
- recovery behaviors: 0
- final reported distance remaining: approximately 0.045 m

### Learning
Nav2 could now be controlled and evaluated without manual goal placement in RViz.

### Decision
Build a deterministic benchmark runner on top of the navigation action interface.

---

## Stage 2 — First Repeatable Baseline

### Experiment
Executed the first deterministic Nav2 benchmark from a fixed start pose to a fixed goal pose.

### Result
- scenario: S01 basic point-to-point
- status: SUCCESS
- navigation time: 17.900 s
- path length: 1.981 m
- recoveries: 0
- final position error: 0.048 m

### Learning
The benchmark could autonomously reposition the robot, execute a measured navigation task, collect objective metrics, and save machine-readable evidence.

### Decision
Expand the benchmark into a fixed scenario suite before allowing an agent to modify navigation parameters.

---

## Stage 3 — Baseline Benchmark Frozen

### Evaluation
Four fixed navigation scenarios were executed using the default TurtleBot3 Nav2 configuration.

### Results
- navigation success: 4/4 (100%)
- mean navigation time: 18.600 s
- mean path length: 2.633 m
- total recoveries: 0

Individual scenario times:
- S01: 14.7 s
- S02: 16.8 s
- S03: 15.0 s
- S04: 27.9 s

### Learning
The default Nav2 configuration already achieved perfect completion on the selected benchmark, so success rate alone provided no optimization headroom.

### Decision
Use mean navigation time as the primary optimization metric while preserving reliability.

---

## Experiment 001 — Increase Translational Speed

### Hypothesis
A moderate increase in translational velocity could reduce navigation time without sacrificing reliability.

### Change
- `FollowPath.max_vel_x`: 0.22 → 0.28 m/s
- `FollowPath.max_speed_xy`: 0.22 → 0.28 m/s

### Result
- baseline mean navigation time: 18.600 s
- experiment mean navigation time: 18.325 s
- apparent improvement: 1.48%
- success rate: 100%
- recoveries: 0
- S03 final position error: 0.237 m

### Initial Decision
Rejected under the original position-error evaluation rule.

### Learning
The higher linear speed produced only a small aggregate time improvement and increased endpoint variation.

### Next Step
Restore translational velocity and investigate angular velocity as a separate optimization dimension.

---

## Experiment 002 — Increase Angular Velocity

### Hypothesis
Because the benchmark includes significant turning and heading changes, angular velocity could provide a better optimization direction than increasing translational speed.

### Change
- `FollowPath.max_vel_x`: restored to 0.22 m/s
- `FollowPath.max_speed_xy`: restored to 0.22 m/s
- `FollowPath.max_vel_theta`: 1.00 → 1.20 rad/s

### Result
- baseline mean navigation time: 18.600 s
- experiment mean navigation time: 17.575 s
- apparent improvement: 5.51%
- success rate: 100%
- recoveries: 0
- S03 final position error: 0.153 m

### Initial Decision
Rejected because the original evaluator used a 0.150 m position-error threshold.

### Learning
Angular velocity was a more promising tuning dimension than translational speed.

### Next Step
Test a smaller angular-velocity increase.

---

## Experiment 003 — Moderate Angular Velocity

### Change
- `FollowPath.max_vel_theta`: 1.00 → 1.10 rad/s

### Result
- experiment mean navigation time: 19.050 s
- hard constraints under the original evaluator: passed
- primary metric: worse than baseline

### Decision
Rejected.

### Learning
The relationship between angular velocity and total traversal time was not monotonic. Simply increasing or decreasing the parameter was not enough; the workflow needed measured search rather than directional assumptions.

---

## Experiment 004 — First AI-Proposed Experiment

### Agent
NavTune Tuning Agent using `openai/gpt-oss-20b` through Groq.

### Evidence Used by Agent
- Experiment 002: `max_vel_theta = 1.20` reduced mean time to 17.575 s but narrowly failed the original position-error gate.
- Experiment 003: `max_vel_theta = 1.10` satisfied the original accuracy rule but increased mean time to 19.050 s.

### Agent Hypothesis
An intermediate angular velocity could preserve part of the speed benefit of Experiment 002 while satisfying the original evaluator.

### Agent Proposal
- `FollowPath.max_vel_theta`: 1.00 → 1.15 rad/s

### Tool Execution
The proposal was validated against predefined bounds and applied through the controlled ROS parameter tool.

### Result
- mean navigation time: 18.600 s
- baseline mean navigation time: 18.600 s
- improvement: 0.00%
- success rate: 100%
- recoveries: 0

### Decision
Rejected.

### Learning
The intermediate angular-velocity setting preserved reliability but produced no measurable improvement over the baseline.

---

## Experiment 005 — Repeated Validation of an AI-Selected Candidate

### Agent Proposal
Increase `linear_speed_cap` from 0.22 to 0.24 m/s.

### Single-Run Result
- baseline mean navigation time: 18.600 s
- candidate mean navigation time: 18.500 s
- apparent improvement: 0.54%
- success rate: 100%
- recoveries: 0

The single-run deterministic verifier issued a provisional KEEP.

### Repeated Validation

Baseline:
- mean navigation time: 17.892 ± 1.047 s

Candidate:
- mean navigation time: 18.100 ± 1.408 s
- relative change: -1.16%
- maximum position error: 0.260 m
- recoveries: 0

### Final Decision
Rejected after repeated validation.

### Learning
The apparent 0.54% improvement was smaller than run-to-run simulation variability. Repeated testing showed that the candidate was actually slower on average.

### Engineering Change
A single benchmark can identify a promising candidate, but repeated validation is required before a configuration is promoted.

### Engineering Insight
An autonomous tuning system should not optimize against one noisy experiment. Repeated physical or simulated evaluation is part of the decision loop, not merely a reporting step.

---

## Evaluator Correction — Aligning Metrics with the Running Nav2 Stack

Repeated baseline validation showed that the original 0.150 m position-error hard constraint was inconsistent with the deployed Nav2 configuration.

Inspection of the running Controller Server confirmed:

- active goal checker: `general_goal_checker`
- plugin: `nav2_controller::SimpleGoalChecker`
- XY goal tolerance: 0.25 m
- yaw goal tolerance: 0.25 rad
- stateful: true

The benchmark was corrected so that:

- navigation success is a hard constraint,
- zero recoveries is a hard constraint,
- final position error is reported as a quality metric,
- the deployed Nav2 0.25 m XY goal tolerance is recorded as the system reference,
- final position is measured from the settled AMCL pose rather than the last action-feedback sample.

### Learning
The evaluator itself is part of the optimization system. A configuration should not be rejected because of a benchmark assumption that does not match the deployed navigation stack.

---

## Final Repeated Validation — `max_vel_theta = 1.20`

The strongest previously observed configuration was re-evaluated under the corrected protocol.

### Baseline
- `max_vel_x`: 0.22 m/s
- `max_speed_xy`: 0.22 m/s
- `max_vel_theta`: 1.00 rad/s
- mean navigation time: 17.800 ± 0.527 s

### NavTune
- `max_vel_x`: 0.22 m/s
- `max_speed_xy`: 0.22 m/s
- `max_vel_theta`: 1.20 rad/s
- mean navigation time: 17.433 ± 0.977 s

### Result
- observed average navigation-time reduction: 2.06%
- navigation success: 100%
- recoveries: 0
- maximum measured final position error: 0.242 m
- Nav2 configured XY goal-tolerance reference: 0.250 m
- complete repetitions per configuration: 3
- scenarios per repetition: 4
- scenario executions per configuration: 12

### Decision
Accepted as the final tested configuration.

The performance difference is modest and variability remains visible, so the 2.06% result is reported as an observed repeated-evaluation improvement rather than as a claim of statistical significance.

### Key Learning
The most important improvement to NavTune was not a larger velocity value—it was improving the evaluator. A tuning agent can optimize the wrong objective perfectly if its acceptance criteria do not match the deployed system.
