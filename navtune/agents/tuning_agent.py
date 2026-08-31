import json
import os
import subprocess
from pathlib import Path


PROJECT_ROOT = Path.home() / "navtune_ws" / "src" / "navtune"

BASELINE_FILE = (
    PROJECT_ROOT
    / "results"
    / "baseline"
    / "FROZEN_BASELINE.json"
)

OPTIMIZATION_FILE = (
    PROJECT_ROOT
    / "config"
    / "optimization.json"
)

VERIFIER_FEEDBACK_FILE = (
    PROJECT_ROOT
    / "trajectories"
    / "verifier_agent_feedback_004.json"
)


def load_json(path):
    with open(path) as f:
        return json.load(f)


def experiment_summary(number, change, decision):
    path = (
        PROJECT_ROOT
        / "results"
        / f"experiment_{number:03d}"
        / "summary.json"
    )

    data = load_json(path)

    errors = [
        r["final_position_error_m"]
        for r in data["results"]
        if r.get("final_position_error_m") is not None
    ]

    return {
        "experiment": number,
        "change": change,
        "mean_navigation_time_sec":
            data["summary"]["mean_navigation_time_sec"],
        "success_rate":
            data["summary"]["success_rate"],
        "total_recoveries":
            data["summary"]["total_recoveries"],
        "max_position_error_m":
            max(errors) if errors else None,
        "decision": decision
    }


def call_groq(prompt):

    api_key = os.environ.get("GROQ_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY environment variable is not set"
        )

    payload = {
        "model": "openai/gpt-oss-20b",
        "input": prompt,
        "reasoning": {
            "effort": "low"
        }
    }

    command = [
        "curl",
        "-sS",
        "https://api.groq.com/openai/v1/responses",
        "-H",
        f"Authorization: Bearer {api_key}",
        "-H",
        "Content-Type: application/json",
        "-H",
        "Accept-Encoding: identity",
        "-d",
        json.dumps(payload)
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=90
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"curl failed:\n{result.stderr}"
        )

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(
            f"Groq returned invalid JSON:\n{result.stdout}"
        )

    if data.get("error"):
        raise RuntimeError(
            f"Groq API error:\n{data['error']}"
        )

    for item in data.get("output", []):

        if item.get("type") != "message":
            continue

        for content in item.get("content", []):

            if content.get("type") == "output_text":
                return content["text"]

    raise RuntimeError(
        f"No output_text returned by Groq:\n{result.stdout}"
    )


def clean_json(text):

    text = text.strip()

    if text.startswith("```"):
        lines = text.splitlines()
        lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        text = "\n".join(lines)

    # Safety in case model adds prose around JSON
    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1:
        raise ValueError(
            f"Agent did not return JSON:\n{text}"
        )

    return json.loads(
        text[start:end + 1]
    )


def main():

    baseline = load_json(BASELINE_FILE)
    optimization = load_json(OPTIMIZATION_FILE)
    verifier_feedback = load_json(VERIFIER_FEEDBACK_FILE)

    history = [
        experiment_summary(
            1,
            {
                "linear_speed_cap": {
                    "from": 0.22,
                    "to": 0.28
                }
            },
            "REJECTED: position constraint violation"
        ),

        experiment_summary(
            2,
            {
                "max_vel_theta": {
                    "from": 1.00,
                    "to": 1.20
                }
            },
            "REJECTED: S03 error 0.153 m > 0.150 m"
        ),

        experiment_summary(
            3,
            {
                "max_vel_theta": {
                    "from": 1.00,
                    "to": 1.10
                }
            },
            "REJECTED: mean time worse than baseline"
        )
    ]

    context = {
        "baseline": baseline["summary"],

        "accepted_configuration": {
            "linear_speed_cap": 0.22,
            "max_vel_theta": 1.00
        },

        "optimization_space": optimization,

        "experiment_history": history,
        "latest_verifier_feedback": verifier_feedback["feedback"]
    }

    prompt = f"""
You are NavTune's Navigation Tuning Agent.

NavTune autonomously optimizes ROS 2 Nav2 parameters
through controlled Gazebo experiments.

You must select the NEXT experiment.

OBJECTIVE
Minimize mean navigation time.

HARD CONSTRAINTS
- success rate must remain 1.0
- total recoveries must remain 0
- every final position error must be <= 0.150 m

ENGINEERING RULES
- Change exactly ONE optimization dimension.
- Stay strictly inside the supplied parameter bounds.
- Do not repeat an experiment.
- Use the measured history as evidence.
- A rejected configuration is not an accepted configuration.
- Do not simply maximize a parameter.
- Prefer an informative, targeted experiment.
- Explain why this experiment follows from previous evidence.
- Current accepted configuration remains the baseline configuration.

EXPERIMENT DATA

{json.dumps(context, indent=2)}

Return JSON ONLY using this exact structure:

{{
  "hypothesis": "engineering hypothesis",
  "parameter": "linear_speed_cap or max_vel_theta",
  "current_value": 0.0,
  "proposed_value": 0.0,
  "reason": "why this experiment is appropriate",
  "expected_effect": "what should change if the hypothesis is correct",
  "evidence_used": [
    "specific measured evidence"
  ]
}}
"""

    print()
    print("Calling NavTune Tuning Agent...")

    raw = call_groq(prompt)

    proposal = clean_json(raw)

    # --------------------------------------------------
    # Basic safety validation
    # --------------------------------------------------

    parameter = proposal["parameter"]
    proposed = float(proposal["proposed_value"])

    parameters = optimization["parameters"]

    if parameter not in parameters:
        raise RuntimeError(
            f"Agent selected unsupported parameter: {parameter}"
        )

    bounds = parameters[parameter]

    if not (
        bounds["min"]
        <= proposed
        <= bounds["max"]
    ):
        raise RuntimeError(
            f"Agent proposed {proposed}, outside bounds "
            f"{bounds['min']}–{bounds['max']}"
        )

    # --------------------------------------------------
    # Save trajectory
    # --------------------------------------------------

    trajectory_dir = PROJECT_ROOT / "trajectories"

    trajectory_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    trajectory = {
        "agent": "NavTune Tuning Agent",
        "model": "openai/gpt-oss-20b via Groq",
        "input_context": context,
        "proposal": proposal
    }

    output_file = (
        trajectory_dir
        / "tuning_agent_proposal_005.json"
    )

    with open(output_file, "w") as f:
        json.dump(
            trajectory,
            f,
            indent=2
        )

    # --------------------------------------------------
    # Display result
    # --------------------------------------------------

    print()
    print("=" * 60)
    print("NAVTUNE TUNING AGENT — EXPERIMENT 005")
    print("=" * 60)

    print("\nHYPOTHESIS")
    print(proposal["hypothesis"])

    print("\nPROPOSED CHANGE")
    print(
        f"{proposal['parameter']}: "
        f"{proposal['current_value']} "
        f"→ {proposal['proposed_value']}"
    )

    print("\nREASON")
    print(proposal["reason"])

    print("\nEXPECTED EFFECT")
    print(proposal["expected_effect"])

    print("\nEVIDENCE USED")

    for evidence in proposal["evidence_used"]:
        print(f"- {evidence}")

    print()
    print("Safety check: PASSED parameter bounds")

    print()
    print(f"Trajectory saved:")
    print(output_file)

    print("=" * 60)


if __name__ == "__main__":
    main()
