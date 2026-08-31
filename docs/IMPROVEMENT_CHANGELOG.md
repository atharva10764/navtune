# NavTune Improvement Changelog

## Stage 0 — Deterministic Benchmark Infrastructure

### Goal
Create a repeatable ROS 2 Nav2 simulation benchmark before introducing agents.

### Why
The tuning agent needs objective and reproducible evidence for every parameter change. Without a fixed benchmark, improvements cannot be measured fairly.

### Current Environment
- ROS 2 Humble
- Gazebo Classic 11
- TurtleBot3 Burger
- Nav2
- Python 3.10

### Evidence
Pending initial navigation benchmark.

### Decision
Establish the baseline simulation and automated evaluation pipeline before implementing the agent workflow.

## Stage 1 — Programmatic Nav2 Control Verified

### Change
Replaced manual RViz-only navigation with direct use of the ROS 2 `NavigateToPose` action.

### Evidence
A programmatically issued navigation goal completed successfully in Gazebo.

Observed trial:
- Result: SUCCEEDED
- Navigation time: approximately 14.3 seconds
- Recovery behaviors: 0
- Final reported distance remaining: approximately 0.045 m

### Learning
Nav2 can now be controlled and evaluated without human interaction through RViz.

### Decision
Build a deterministic benchmark runner on top of the navigation action interface.

## Stage 2 — First Repeatable Baseline

### Experiment
Executed the first deterministic Nav2 benchmark from a fixed start pose to a fixed goal pose.

### Result
- Scenario: S01 basic point-to-point
- Status: SUCCESS
- Navigation time: 17.900 s
- Path length: 1.981 m
- Recoveries: 0
- Final position error: 0.048 m

### Learning
The benchmark can autonomously reposition the robot, execute a measured navigation task, collect objective metrics, and save machine-readable evidence.

### Decision
Expand the benchmark into a small fixed scenario suite before allowing an agent to modify navigation parameters.

## Stage 3 — Baseline Benchmark Frozen

### Evaluation
Four fixed navigation scenarios were executed using the default TurtleBot3 Nav2 configuration.

### Results
- Navigation success: 4/4 (100%)
- Mean navigation time: 18.600 s
- Mean path length: 2.633 m
- Total recoveries: 0

Individual scenario times:
- S01: 14.7 s
- S02: 16.8 s
- S03: 15.0 s
- S04: 27.9 s

### Learning
The default Nav2 configuration already achieves perfect completion on the selected benchmark, so success rate alone provides no optimization headroom.

### Decision
Use mean navigation time as the primary optimization metric while enforcing reliability constraints:
- Success rate must remain 100%
- Recoveries must remain 0 where possible
- Final position error must remain acceptable

## Experiment 001 — Increase Translational Speed

### Hypothesis
The baseline completed all scenarios successfully with zero recoveries, suggesting that a moderate increase in translational velocity could reduce navigation time without sacrificing reliability.

### Change
- FollowPath.max_vel_x: 0.22 → 0.28 m/s
- FollowPath.max_speed_xy: 0.22 → 0.28 m/s

### Result
- Baseline mean navigation time: 18.600 s
- Experiment mean navigation time: 18.325 s
- Improvement: 1.48%
- Success rate: 100%
- Recoveries: 0
- S03 final position error: 0.237 m

### Decision
REJECTED.

### Learning
The higher linear speed produced only a small aggregate time improvement and caused S03 to exceed the 0.15 m position-error constraint. Increasing translational speed alone was therefore not a reliable optimization direction.

### Next Step
Rollback translational velocity and investigate angular velocity as a separate optimization dimension.

## Experiment 002 — Increase Angular Velocity

### Hypothesis
Experiment 001 showed that increasing translational speed degraded positional accuracy. Because the benchmark includes significant turning and heading changes, angular velocity may provide a better optimization direction.

### Change
- FollowPath.max_vel_x: restored to 0.22 m/s
- FollowPath.max_speed_xy: restored to 0.22 m/s
- FollowPath.max_vel_theta: 1.00 → 1.20 rad/s

### Result
- Baseline mean navigation time: 18.600 s
- Experiment mean navigation time: 17.575 s
- Improvement: 5.51%
- Success rate: 100%
- Recoveries: 0
- S03 final position error: 0.153 m

### Decision
REJECTED.

### Learning
Increasing angular velocity produced a substantially larger performance improvement than increasing translational velocity. However, the 1.20 rad/s configuration narrowly exceeded the 0.150 m position-error constraint by 0.003 m.

### Next Step
Retain angular velocity as the promising tuning dimension, but reduce the candidate value to 1.10 rad/s and retest.

## Experiment 004 — First AI-Proposed Experiment

### Agent
NavTune Tuning Agent using openai/gpt-oss-20b via Groq.

### Evidence Used by Agent
- Experiment 002: max_vel_theta 1.20 rad/s reduced mean navigation time to 17.575 s but exceeded the position-error constraint by 0.003 m.
- Experiment 003: max_vel_theta 1.10 rad/s satisfied accuracy but increased mean navigation time to 19.050 s.

### Agent Hypothesis
An intermediate angular velocity could preserve the speed benefit of Experiment 002 while satisfying the 0.150 m position-error constraint.

### Agent Proposal
- FollowPath.max_vel_theta: 1.00 → 1.15 rad/s

### Tool Execution
The proposal was validated against predefined bounds and applied through the NavTune controlled ROS parameter tool.

### Result
- Mean navigation time: 18.600 s
- Baseline mean navigation time: 18.600 s
- Improvement: 0.00%
- Success rate: 100%
- Recoveries: 0
- Hard constraints: passed

### Decision
REJECTED.

### Learning
The intermediate angular-velocity setting preserved reliability but produced no measurable improvement over the baseline. This suggests angular speed alone is not sufficient to improve the current benchmark consistently.

## Experiment 005 — Repeated Validation of AI-Selected Candidate

### Initial Result
The Tuning Agent proposed increasing linear_speed_cap from 0.22 to 0.24 m/s.

A single benchmark run produced:
- Baseline mean navigation time: 18.600 s
- Candidate mean navigation time: 18.500 s
- Apparent improvement: 0.54%
- Success rate: 100%
- Recoveries: 0

The single-run deterministic verifier therefore issued a provisional KEEP.

### Repeated Validation
The baseline and candidate configurations were each evaluated across three additional complete benchmark runs.

Baseline:
- Mean navigation time: 17.892 ± 1.047 s

NavTune candidate:
- Mean navigation time: 18.100 ± 1.408 s
- Relative change: -1.16%
- Maximum position error: 0.260 m
- Recoveries: 0

### Final Decision
REJECTED AFTER REPEATED VALIDATION.

### Learning
The apparent 0.54% improvement from a single benchmark run was smaller than run-to-run simulation variability. Repeated validation showed that the candidate was actually slower on average and produced a position-error violation.

### Engineering Change
Future NavTune candidates must pass repeated validation before they can become an accepted configuration. A single benchmark may produce only a PROVISIONAL_KEEP.

### Hot Take
An autonomous tuning agent should not optimize against a noisy single experiment. Repeated physical or simulated evaluation is part of the agent's reasoning system, not merely a final reporting step.

## Evaluation Correction — Ground Truthing the Acceptance Criterion

Repeated baseline validation showed that the original 0.150 m position-error hard constraint was inconsistent with the deployed Nav2 configuration.

Inspection of the running Controller Server confirmed:

- Active goal checker: general_goal_checker
- Plugin: nav2_controller::SimpleGoalChecker
- XY goal tolerance: 0.25 m
- Yaw goal tolerance: 0.25 rad
- Stateful: true

The benchmark was therefore corrected so that:

- Navigation success is a hard constraint.
- Zero recoveries is a hard constraint.
- Final position error is reported as a quality metric.
- The deployed Nav2 0.25 m XY goal tolerance is recorded as the system reference.
- Final position is measured from the settled AMCL pose rather than the last action feedback sample.

This correction prevented NavTune from rejecting configurations based on an evaluator assumption that did not match the actual navigation system.

## Final Repeated Validation — max_vel_theta 1.20

The strongest previously observed configuration was re-evaluated under the corrected protocol.

### Baseline
- max_vel_x: 0.22 m/s
- max_speed_xy: 0.22 m/s
- max_vel_theta: 1.00 rad/s
- Mean navigation time: 17.800 ± 0.527 s

### NavTune
- max_vel_x: 0.22 m/s
- max_speed_xy: 0.22 m/s
- max_vel_theta: 1.20 rad/s
- Mean navigation time: 17.433 ± 0.977 s

### Result
- Average navigation-time reduction: 2.06%
- 100% navigation success
- 0 recoveries
- Maximum measured final position error: 0.242 m
- Nav2 configured XY goal-tolerance reference: 0.250 m
- 3 complete repetitions per configuration
- 4 scenarios per repetition
- 12 scenario executions per configuration

### Final Decision
FINAL KEEP.

The measured performance improvement is modest and variability remains visible, so the 2.06% result is reported as an observed repeated-evaluation improvement rather than as a claim of statistical significance.

### Key Learning
The most important improvement to NavTune was not a larger velocity value—it was improving the evaluator. A tuning agent can optimize the wrong objective perfectly if its acceptance criteria do not match the deployed system.
