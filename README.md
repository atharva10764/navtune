# NavTune

**Agentic closed-loop tuning for ROS 2 Nav2**

NavTune is a ROS 2 navigation-tuning workflow that combines LLM-based experiment selection with bounded ROS parameter execution, deterministic benchmarking, verification, and repeated validation.

The goal is to replace manual controller tuning—change a parameter, rerun the robot, inspect the result, guess again—with an auditable experimental loop driven by measured evidence.

![NavTune final repeated evaluation](evaluation/final_comparison.png)

## Key Result

After correcting the evaluation protocol and repeating the same four-scenario benchmark across three runs per configuration:

| Configuration | Mean navigation time |
|---|---:|
| Baseline | `17.800 ± 0.527 s` |
| NavTune | `17.433 ± 0.977 s` |

**Observed average navigation-time reduction: 2.06%**

The selected configuration preserved:

- 100% navigation success
- zero recoveries
- maximum measured final position error of `0.242 m`
- the deployed Nav2 goal-checker reference of `0.250 m`

The 2.06% result is reported as an observed repeated-evaluation improvement, not as a claim of statistical significance.

---

## Problem

Nav2 tuning is commonly a manual and iterative process:

1. change a controller parameter,
2. launch or reset the robot,
3. execute navigation goals,
4. inspect the behavior,
5. decide what to change next,
6. repeat.

This makes it easy to overfit to a single run or make decisions from qualitative impressions instead of reproducible evidence.

NavTune turns that workflow into a measured loop with fixed scenarios, bounded actions, machine-readable results, and explicit acceptance criteria.

---

## System

Test environment:

- Ubuntu
- ROS 2 Humble
- Nav2
- TurtleBot3 Burger
- Gazebo Classic 11
- AMCL
- DWB local planner
- Python 3.10
- Groq Responses API
- `openai/gpt-oss-20b`

The benchmark contains four fixed navigation scenarios covering point-to-point travel, reverse navigation, longer turning routes, and cross-map travel.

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
                    │ hypothesis +       │
                    │ parameter proposal │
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

A separate repeated-validation gate is used before promoting a candidate to the final configuration.

The LLM does not receive unrestricted shell or ROS access. It selects only from predefined optimization dimensions and bounded parameter ranges.

---

## Agent Design

### Tuning Agent

Inputs:

- baseline metrics
- experiment history
- current accepted configuration
- bounded optimization space
- Verification Agent feedback

Outputs:

- engineering hypothesis
- one proposed parameter change
- expected effect
- reasoning
- measured evidence used

### Verification / Critic Agent

Inputs:

- recorded ROS tool trace
- measured benchmark results
- deterministic verification result

Outputs:

- what improved
- what regressed
- interpretation
- engineering lesson
- recommended next direction

The Verification Agent cannot override deterministic measurements or hard-constraint decisions.

### Controlled ROS Tool

The agent proposal is mapped onto a small allow-list of ROS parameters. The tool validates the requested value against predefined bounds before applying it to `/controller_server`.

This prevents the model from executing arbitrary shell commands or changing arbitrary robot parameters.

---

## Optimization Objective

### Primary metric

Minimize:

`mean_navigation_time_sec`

### Hard constraints

- `NavigateToPose` success rate must remain 100%
- total recoveries must remain zero

### Quality metric

Final position error is reported from the settled AMCL pose.

The deployed Nav2 goal checker is:

```text
general_goal_checker
nav2_controller::SimpleGoalChecker
xy_goal_tolerance  = 0.25 m
yaw_goal_tolerance = 0.25 rad
stateful           = true
```

---

## Parameter Search Space

| Optimization dimension | Baseline | Allowed range |
|---|---:|---:|
| Linear speed cap | `0.22 m/s` | `0.15–0.40 m/s` |
| Maximum angular velocity | `1.00 rad/s` | `0.60–1.50 rad/s` |

The linear speed dimension maps to:

- `FollowPath.max_vel_x`
- `FollowPath.max_speed_xy`

The angular speed dimension maps to:

- `FollowPath.max_vel_theta`

---

## Experiment Summary

### Experiment 001 — Linear speed `0.22 → 0.28`

- mean navigation time: `18.325 s`
- apparent improvement: `1.48%`
- success: 100%
- recoveries: 0
- endpoint behavior became less reliable under the original evaluation rule

**Decision:** rejected.

### Experiment 002 — Angular velocity `1.00 → 1.20`

- mean navigation time: `17.575 s`
- apparent improvement: `5.51%`
- success: 100%
- recoveries: 0
- initially rejected because the original evaluator used a `0.150 m` position-error threshold

This configuration was later revisited after the evaluator was corrected.

### Experiment 003 — Angular velocity `1.00 → 1.10`

- mean navigation time: `19.050 s`
- slower than baseline

**Decision:** rejected.

### Experiment 004 — AI-selected angular velocity `1.00 → 1.15`

- mean navigation time: `18.600 s`
- no improvement
- hard constraints passed

**Decision:** rejected.

### Experiment 005 — AI-selected linear speed `0.22 → 0.24`

A single run appeared slightly better:

- baseline: `18.600 s`
- candidate: `18.500 s`
- apparent improvement: `0.54%`

Repeated validation showed:

- baseline: `17.892 ± 1.047 s`
- candidate: `18.100 ± 1.408 s`
- relative change: `-1.16%`

**Decision:** rejected after repeated validation.

This led to an important workflow change: a single run can identify a candidate, but repeated evaluation is required before a configuration is promoted.

---

## Evaluator Correction

Repeated baseline testing exposed a mismatch between the initial evaluator and the deployed navigation stack.

The benchmark originally treated `0.150 m` final position error as a hard requirement. However, the running Nav2 system used:

```text
general_goal_checker.xy_goal_tolerance = 0.25
general_goal_checker.yaw_goal_tolerance = 0.25
general_goal_checker.stateful = True
```

The baseline itself could exceed the artificial `0.150 m` threshold while Nav2 correctly reported successful navigation.

The evaluation protocol was corrected so that:

- navigation success is a hard constraint,
- zero recoveries is a hard constraint,
- final position error is reported as a quality metric,
- the running Nav2 goal-checker configuration is recorded as the system reference,
- final position is measured from the settled AMCL pose rather than the last action-feedback sample.

This correction made the evaluation criteria consistent with the actual system being tuned.

---

## Final Configuration

The strongest earlier configuration was re-evaluated under the corrected protocol.

### Baseline

```text
FollowPath.max_vel_x      = 0.22 m/s
FollowPath.max_speed_xy   = 0.22 m/s
FollowPath.max_vel_theta  = 1.00 rad/s
```

Repeated result:

`17.800 ± 0.527 s`

### NavTune

```text
FollowPath.max_vel_x      = 0.22 m/s
FollowPath.max_speed_xy   = 0.22 m/s
FollowPath.max_vel_theta  = 1.20 rad/s
```

Repeated result:

`17.433 ± 0.977 s`

Evaluation size:

- 3 complete benchmark repetitions per configuration
- 4 scenarios per repetition
- 12 scenario executions per configuration

Final configuration file:

`config/navtune_final.yaml`

---

## Agent Reliability Lessons

Two model-side errors shaped the final architecture.

First, the Verification Agent inferred that a ROS parameter had not been applied because the measured performance was unchanged. The workflow was corrected to provide the actual ROS tool-execution trace as authoritative evidence.

Later, the Verification Agent attempted to contradict a deterministic KEEP decision. The architecture was changed so that:

> **Deterministic code owns KEEP/REJECT; the LLM only interprets the evidence.**

These failures are preserved because they explain why the current agent/tool boundary exists.

---

## Key Engineering Insight

> **A robot-tuning agent is only as intelligent as its evaluator. If the evaluator is wrong, stronger reasoning simply optimizes the wrong thing more efficiently.**

For NavTune, improving the evaluation loop was more important than exploring additional parameter values.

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
│   ├── ARCHITECTURE.md
│   ├── EXPERIMENT_LOG.md
│   └── REPRODUCIBILITY.md
└── README.md
```

---

## Reproduce

See [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md) for setup, benchmark, agent, and evaluation commands.

---

## Experiment Log

The complete experiment history, including rejected candidates and evaluator changes, is documented in [`docs/EXPERIMENT_LOG.md`](docs/EXPERIMENT_LOG.md).

---

## Evidence and Artifacts

Agent traces:

`trajectories/`

Measured benchmark outputs:

`results/`

Final repeated evaluation:

- `evaluation/corrected_validation.json`
- `evaluation/final_decision.json`
- `evaluation/final_comparison.png`

Architecture details:

`docs/ARCHITECTURE.md`
