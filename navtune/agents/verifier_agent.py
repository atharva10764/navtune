import json
import os
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path.home() / "navtune_ws" / "src" / "navtune"

BASELINE_FILE = (
    PROJECT_ROOT
    / "results"
    / "baseline"
    / "FROZEN_BASELINE.json"
)


def load_json(path):
    with open(path) as f:
        return json.load(f)


def call_groq(prompt):

    api_key = os.environ.get("GROQ_API_KEY")

    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not set")

    payload = {
        "model": "openai/gpt-oss-20b",
        "input": prompt,
        "reasoning": {
            "effort": "low"
        }
    }

    result = subprocess.run(
        [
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
        ],
        capture_output=True,
        text=True,
        timeout=90
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr)

    data = json.loads(result.stdout)

    if data.get("error"):
        raise RuntimeError(str(data["error"]))

    for item in data.get("output", []):

        if item.get("type") != "message":
            continue

        for content in item.get("content", []):

            if content.get("type") == "output_text":
                return content["text"]

    raise RuntimeError("No output_text returned by Groq")


def clean_json(text):

    text = text.strip()

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1:
        raise RuntimeError(
            f"Agent returned invalid output:\n{text}"
        )

    return json.loads(text[start:end + 1])


def main():

    # Default to Experiment 005.
    experiment_number = 5

    if len(sys.argv) > 1:
        experiment_number = int(sys.argv[1])

    exp = f"{experiment_number:03d}"

    experiment_file = (
        PROJECT_ROOT
        / "results"
        / f"experiment_{exp}"
        / "summary.json"
    )

    proposal_file = (
        PROJECT_ROOT
        / "trajectories"
        / f"tuning_agent_proposal_{exp}.json"
    )

    tool_trace_file = (
        PROJECT_ROOT
        / "trajectories"
        / f"experiment_{exp}_tool_trace.json"
    )

    output_file = (
        PROJECT_ROOT
        / "trajectories"
        / f"verifier_agent_feedback_{exp}.json"
    )

    baseline = load_json(BASELINE_FILE)
    experiment = load_json(experiment_file)
    proposal = load_json(proposal_file)
    tool_trace = load_json(tool_trace_file)

    baseline_time = (
        baseline["summary"]["mean_navigation_time_sec"]
    )

    experiment_time = (
        experiment["summary"]["mean_navigation_time_sec"]
    )

    improvement = (
        (baseline_time - experiment_time)
        / baseline_time
        * 100.0
    )

    errors = [
        result["final_position_error_m"]
        for result in experiment["results"]
        if result.get("final_position_error_m") is not None
    ]

    max_error = max(errors) if errors else None

    hard_constraints_passed = (
        experiment["summary"]["success_rate"] == 1.0
        and experiment["summary"]["total_recoveries"] == 0
        and max_error is not None
        and max_error <= 0.150
    )

    primary_metric_improved = (
        experiment_time < baseline_time
    )

    # AUTHORITATIVE DECISION:
    # The LLM does not control this.
    deterministic_decision = (
        "KEEP"
        if hard_constraints_passed
        and primary_metric_improved
        else "REJECT"
    )

    deterministic_result = {
        "baseline_mean_time_sec":
            baseline_time,

        "experiment_mean_time_sec":
            experiment_time,

        "time_improvement_percent":
            round(improvement, 2),

        "success_rate":
            experiment["summary"]["success_rate"],

        "total_recoveries":
            experiment["summary"]["total_recoveries"],

        "max_position_error_m":
            max_error,

        "hard_constraints_passed":
            hard_constraints_passed,

        "primary_metric_improved":
            primary_metric_improved,

        "parameter_application_verified":
            tool_trace["success"],

        "applied_parameter":
            tool_trace["parameter"],

        "applied_value":
            tool_trace["requested_value"],

        "deterministic_decision":
            deterministic_decision
    }

    prompt = f"""
You are NavTune's Verification/Critic Agent.

A deterministic robotics evaluator has already made the
authoritative KEEP/REJECT decision.

YOU CANNOT CHANGE THAT DECISION.

Your role is only to interpret the measured experiment
and provide engineering feedback for future tuning.

BASELINE:
{json.dumps(baseline["summary"], indent=2)}

TUNING AGENT PROPOSAL:
{json.dumps(proposal["proposal"], indent=2)}

AUTHORITATIVE ROS TOOL TRACE:
{json.dumps(tool_trace, indent=2)}

EXPERIMENT RESULT:
{json.dumps(experiment, indent=2)}

AUTHORITATIVE DETERMINISTIC VERIFICATION:
{json.dumps(deterministic_result, indent=2)}

GROUNDING RULES:

1. The ROS tool trace is authoritative evidence of what
   parameter was actually applied.

2. Do not claim an action did not occur when the tool trace
   says success=true.

3. Do not invent measurements.

4. Do not decide KEEP or REJECT. That decision has already
   been made deterministically.

5. Focus on explaining what the measurements imply.

Return JSON only:

{{
  "what_improved": ["..."],
  "what_regressed": ["..."],
  "interpretation": "...",
  "learning": "...",
  "recommended_next_direction": "..."
}}
"""

    raw = call_groq(prompt)

    feedback = clean_json(raw)

    trace = {
        "agent": "NavTune Verification Agent",
        "model": "openai/gpt-oss-20b via Groq",
        "experiment": experiment_number,
        "tool_trace": tool_trace,
        "deterministic_verification":
            deterministic_result,
        "feedback": feedback
    }

    with open(output_file, "w") as f:
        json.dump(trace, f, indent=2)

    print()
    print("=" * 60)
    print(
        f"NAVTUNE VERIFICATION AGENT — EXPERIMENT "
        f"{exp}"
    )
    print("=" * 60)

    print("\nAUTHORITATIVE DECISION")
    print(deterministic_decision)

    print("\nWHAT IMPROVED")

    for item in feedback["what_improved"]:
        print(f"- {item}")

    print("\nWHAT REGRESSED")

    for item in feedback["what_regressed"]:
        print(f"- {item}")

    print("\nINTERPRETATION")
    print(feedback["interpretation"])

    print("\nLEARNING")
    print(feedback["learning"])

    print("\nRECOMMENDED NEXT DIRECTION")
    print(feedback["recommended_next_direction"])

    print()
    print("Trajectory saved:")
    print(output_file)

    print("=" * 60)


if __name__ == "__main__":
    main()
