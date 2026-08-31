# NavTune

**Agentic closed-loop tuning for ROS 2 Nav2**

NavTune is an agentic workflow that proposes, executes, evaluates, and critiques navigation-controller parameter changes against a reproducible ROS 2 + Gazebo benchmark.

Rather than asking an LLM to directly modify robot configuration, NavTune separates reasoning from execution:

1. **Tuning Agent** analyzes benchmark history and proposes one bounded parameter change.
2. **Controlled ROS Tool** validates the proposal against an allowed search space and applies it to Nav2.
3. **Benchmark Runner** executes fixed navigation scenarios in Gazebo and records deterministic metrics.
4. **Deterministic Verifier** evaluates objective and hard constraints.
5. **Verification/Critic Agent** interprets the measured evidence and feeds engineering lessons back into future tuning.
6. **Repeated Validation** prevents noisy one-off improvements from being accepted as final configurations.

---

## Problem

Navigation tuning is often manual and iterative:

- change a controller parameter,
- launch the robot,
- run several goals,
- inspect the behavior,
- guess the next value,
- repeat.

This is time-consuming and makes it easy to optimize from anecdotal observations rather than reproducible evidence.

NavTune turns that process into a bounded, auditable agent workflow.

---

## System

Test environment:

- ROS 2 Humble
- Nav2
- TurtleBot3 Burger
- Gazebo Classic
- AMCL
- DWB local planner
- Groq Responses API
- `openai/gpt-oss-20b`

The benchmark contains four fixed navigation scenarios covering reverse navigation, longer turns, and cross-map travel.

---

## Architecture

```text
                    ┌────────────────────┐
                    │ Experiment Memory  │
                    └─────────┬──────────┘
                              │
                              ▼
                    ┌────────────────────┐
                    │   Tuning Agent     │
                    │  hypothesis +      │
                    │  parameter proposal│
                    └─────────┬──────────┘
                              │
                              ▼
                    ┌────────────────────┐
                    │ Controlled ROS Tool│
                    │ bounds + mapping   │
                    └─────────┬──────────┘
                              │
                              ▼
                    ┌────────────────────┐
                    │ ROS 2 Nav2/Gazebo  │
                    └─────────┬──────────┘
                              │
                              ▼
                    ┌────────────────────┐
                    │ Benchmark Runner   │
                    │ time/path/error    │
                    └─────────┬──────────┘
                              │
                              ▼
                    ┌────────────────────┐
                    │ Deterministic      │
                    │ Verifier           │
                    └─────────┬──────────┘
                              │
                              ▼
                    ┌────────────────────┐
                    │ Verification Agent │
                    │ interpretation +   │
                    │ engineering lesson │
                    └─────────┬──────────┘
                              │
                              └──────► memory
```

The LLM never has unrestricted shell or ROS access. It selects only from predefined parameters and bounded ranges.

---

## Optimization Objective

### Primary metric

Minimize:

`mean_navigation_time_sec`

### Hard constraints

- 100% `NavigateToPose` success
- zero recoveries

### Quality metric

Final position error is reported using the settled AMCL pose.

The deployed Nav2 configuration uses:

- `general_goal_checker`
- `nav2_controller::SimpleGoalChecker`
- XY goal tolerance: `0.25 m`
- yaw goal tolerance: `0.25 rad`
- stateful: `true`

---

## Parameter Search Space

NavTune currently exposes two safe optimization dimensions:

| Parameter | Baseline | Allowed range |
|---|---:|---:|
| Linear speed cap | 0.22 m/s | 0.15–0.40 |
| Maximum angular velocity | 1.00 rad/s | 0.60–1.50 |

The linear-speed dimension maps to both:

- `FollowPath.max_vel_x`
- `FollowPath.max_speed_xy`

The angular-speed dimension maps to:

- `FollowPath.max_vel_theta`

---

## Experiment History

### Experiment 001

`linear_speed_cap: 0.22 → 0.28`

Result:

- mean time: 18.325 s
- initially rejected because of the original position-error evaluation rule

Learning:

Higher translational speed produced only a small single-run gain and increased endpoint variation.

### Experiment 002

`max_vel_theta: 1.00 → 1.20`

Initial result:

- mean time: 17.575 s
- apparent improvement: 5.51%

It was initially rejected because final error was 0.153 m against an evaluator threshold of 0.150 m.

Later benchmark validation showed that this evaluator threshold did not match the actual Nav2 goal checker.

### Experiment 003

`max_vel_theta: 1.00 → 1.10`

Result:

- mean time: 19.050 s
- slower than baseline

Decision: reject.

### Experiment 004 — AI selected

The Tuning Agent analyzed previous evidence and proposed:

`max_vel_theta: 1.00 → 1.15`

Result:

- mean time: 18.600 s
- no improvement

Decision: reject.

### Experiment 005 — AI selected

Following Verification Agent feedback, the Tuning Agent proposed:

`linear_speed_cap: 0.22 → 0.24`

Single-run result:

- baseline: 18.600 s
- candidate: 18.500 s
- apparent gain: 0.54%

The deterministic checker provisionally accepted the candidate.

However, repeated validation showed:

- baseline: 17.892 ± 1.047 s
- candidate: 18.100 ± 1.408 s
- relative change: -1.16%
- candidate maximum final error: 0.260 m

The apparent improvement was therefore rejected as simulation variability.

This introduced a new NavTune rule:

> A single experiment can produce only a provisional improvement. Final acceptance requires repeated validation.

---

## Evaluator Correction

Repeated baseline testing exposed a problem in the original evaluation design.

The benchmark initially used a manually chosen `0.150 m` final-position-error hard threshold.

But the deployed ROS 2 system was configured with:

```text
general_goal_checker.xy_goal_tolerance = 0.25
general_goal_checker.yaw_goal_tolerance = 0.25
general_goal_checker.stateful = True
```

The baseline itself frequently exceeded the artificial 0.150 m threshold while Nav2 correctly reported successful navigation.

NavTune therefore changed the evaluator rather than changing the data:

- navigation success remains a hard requirement,
- zero recoveries remains a hard requirement,
- position error is reported as a quality metric,
- actual Nav2 configuration is recorded as the system reference,
- final position is measured from the settled AMCL pose.

This was one of the most important engineering iterations in the project.

---

# Final Result

The strongest configuration was re-evaluated after correcting the benchmark.

## Baseline

```text
FollowPath.max_vel_x      = 0.22 m/s
FollowPath.max_speed_xy   = 0.22 m/s
FollowPath.max_vel_theta  = 1.00 rad/s
```

Repeated evaluation:

`17.800 ± 0.527 s`

## NavTune

```text
FollowPath.max_vel_x      = 0.22 m/s
FollowPath.max_speed_xy   = 0.22 m/s
FollowPath.max_vel_theta  = 1.20 rad/s
```

Repeated evaluation:

`17.433 ± 0.977 s`

### Observed result

**2.06% lower average navigation time**

while preserving:

- 100% navigation success
- zero recoveries
- maximum measured final position error: 0.242 m
- configured Nav2 XY goal-tolerance reference: 0.250 m

Each configuration was tested over:

- 3 complete benchmark repetitions
- 4 scenarios per repetition
- 12 scenario executions per configuration

The 2.06% value is reported as the observed average result, not as a claim of statistical significance.

---

## Why Agents?

NavTune uses agents only for tasks that benefit from contextual reasoning.

### Tuning Agent

Inputs:

- baseline
- experiment history
- accepted configuration
- allowed parameter space
- Verification Agent feedback

Outputs:

- hypothesis
- one proposed parameter change
- reasoning
- expected effect
- evidence used

### Verification/Critic Agent

Inputs:

- actual ROS tool trace
- measured benchmark results
- deterministic decision

Outputs:

- interpretation
- regressions
- lessons
- recommended next direction

The Verification Agent cannot override deterministic measurements or hard-constraint decisions.

---

## Agent Reliability Lessons

During development, the Verification Agent incorrectly inferred that a ROS parameter had not been applied because the resulting performance was unchanged.

The workflow was corrected to provide the actual ROS tool-execution trace as authoritative evidence.

Later, the Verification Agent also attempted to contradict a deterministic KEEP decision.

The architecture was changed again:

**deterministic code owns KEEP/REJECT; the LLM only interprets the evidence.**

These failures became improvements to the agent architecture rather than hidden errors.

---

## Hot Take

> **A robot-tuning agent is only as intelligent as its evaluator. If the evaluator is wrong, stronger reasoning simply optimizes the wrong thing more efficiently.**

NavTune found that improving the evaluation loop was ultimately more important than exploring more parameter values.

---

## Repository Structure

```text
navtune/
├── config/
│   ├── baseline_nav2.yaml
│   ├── navtune_final.yaml
│   ├── optimization.json
│   └── optimization_original.json
│
├── scenarios/
│   └── benchmark.json
│
├── navtune/
│   ├── agents/
│   │   ├── tuning_agent.py
│   │   └── verifier_agent.py
│   ├── benchmark/
│   │   └── runner.py
│   └── tools/
│       ├── apply_proposal.py
│       └── verifier.py
│
├── results/
├── trajectories/
├── evaluation/
├── docs/
└── README.md
```

---

## Reproduce

See:

`docs/REPRODUCIBILITY.md`

for complete setup and benchmark instructions.

---

## Evidence

Representative agent traces are stored in:

```text
trajectories/
```

including:

- Tuning Agent proposals
- controlled ROS tool traces
- Verification Agent feedback

Measured benchmark outputs are stored in:

```text
results/
```

and final repeated evaluation is stored in:

```text
evaluation/corrected_validation.json
evaluation/final_decision.json
```

---

## Final Configuration

`config/navtune_final.yaml`

Selected change:

```yaml
FollowPath:
  max_vel_theta: 1.2
```

All other tested controller parameters remain at baseline values.
