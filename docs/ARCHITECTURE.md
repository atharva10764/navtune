# NavTune Architecture

```mermaid
flowchart TD
    M[Experiment Memory] --> A[Tuning Agent]

    A -->|Structured Proposal| T[Controlled ROS Parameter Tool]

    T -->|Bounded Parameter Update| N[ROS 2 Nav2 + Gazebo]

    N --> B[Benchmark Runner]

    B --> D[Deterministic Verifier]

    D -->|Measured Evidence| V[Verification / Critic Agent]

    V -->|Engineering Feedback| M

    D --> R[Repeated Validation Gate]

    R -->|Robust Improvement| F[Final NavTune Configuration]

    R -->|Regression or Noise| M
```

## Responsibility Split

### Agent reasoning

The Tuning Agent:

- analyzes prior experiments,
- forms a hypothesis,
- proposes one bounded parameter change,
- explains the evidence behind the proposal.

The Verification Agent:

- interprets measured results,
- identifies improvements and regressions,
- extracts engineering lessons,
- recommends the next direction.

### Deterministic software

Deterministic components:

- enforce parameter bounds,
- execute ROS parameter changes,
- run benchmark scenarios,
- calculate navigation metrics,
- evaluate hard constraints,
- own KEEP / REJECT decisions,
- perform repeated validation.

The LLM does not receive unrestricted shell or ROS access and cannot override measured evidence.
