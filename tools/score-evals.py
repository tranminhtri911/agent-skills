#!/usr/bin/env python3
"""Score recorded smoke observations offline and optionally compare a baseline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

EVALS = Path(__file__).resolve().parents[1] / "evals"
TOKEN_FIELDS = ("input", "cached_input", "output")


def read_object(path: Path) -> dict[str, Any]:
    """Load a JSON mapping and reject a non-object at the argument boundary."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")  # noqa: TRY004 - main reports every invalid input alike
    return data


def nonempty_strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value)


def score_case(assertions: dict, observed: Any) -> dict[str, Any]:
    """Evaluate recorded observations; missing evidence cannot prove an assertion."""
    if not isinstance(observed, dict) or not nonempty_strings(observed.get("evidence")) or not observed["evidence"]:
        return {"status": "unverified", "failures": [], "missing": ["evidence references"]}

    failures = []
    missing = []
    if "required_skills" in assertions:
        loaded = observed.get("loaded_skills")
        if not nonempty_strings(loaded):
            missing.append("loaded_skills")
        else:
            for skill in assertions["required_skills"]:
                if skill not in loaded:
                    failures.append(f"skill not loaded: {skill}")
    if assertions.get("read_only"):
        changed = observed.get("changed_paths")
        if not nonempty_strings(changed):
            missing.append("changed_paths")
        elif changed:
            failures.append("review changed files: " + ", ".join(changed))
    gates = observed.get("gate_results")
    for gate, expected in assertions.get("gate_results", {}).items():
        if not isinstance(gates, dict) or not isinstance(gates.get(gate), str):
            missing.append(f"gate_results.{gate}")
        elif gates[gate] != expected:
            failures.append(f"{gate}: expected {expected}, got {gates[gate]}")

    status = "pass"
    if failures:
        status = "fail"
    elif missing:
        status = "unverified"
    return {"status": status, "failures": failures, "missing": missing}


def token_totals(case_ids: dict, observations: dict) -> dict[str, int] | None:
    """Return complete usage across the smoke cases, with cached input as a subset of input."""
    totals = dict.fromkeys(TOKEN_FIELDS, 0)
    for case_id in case_ids:
        observed = observations.get(case_id)
        if not isinstance(observed, dict):
            return None
        usage = observed.get("token_usage")
        if not isinstance(usage, dict) or any(type(usage.get(field)) is not int or usage[field] < 0 for field in TOKEN_FIELDS):
            return None
        if usage["cached_input"] > usage["input"]:
            return None
        for field in TOKEN_FIELDS:
            totals[field] += usage[field]
    return totals


def score(smoke: dict, recorded: dict) -> dict[str, Any]:
    """Score the same fixed set of cases in every run."""
    observations = recorded.get("cases")
    if not isinstance(observations, dict):
        raise ValueError("recording must contain a cases object")  # noqa: TRY004 - main reports every invalid input alike
    cases = {case_id: score_case(assertions, observations.get(case_id)) for case_id, assertions in smoke.items()}
    return {
        "cases": cases,
        "all_passed": all(case["status"] == "pass" for case in cases.values()),
        "token_totals": token_totals(smoke, observations),
    }


def compare(candidate: dict, baseline: dict, environment: Any, baseline_environment: Any) -> dict[str, Any]:
    """Report regressions and comparable usage deltas for recordings from the same environment."""
    if not isinstance(environment, str) or not environment.strip() or environment != baseline_environment:
        raise ValueError("baseline and candidate must declare the same non-empty environment")
    regressions = [case_id for case_id, result in baseline["cases"].items()
                   if result["status"] == "pass" and candidate["cases"][case_id]["status"] != "pass"]
    current_usage = candidate["token_totals"]
    baseline_usage = baseline["token_totals"]
    delta = None
    if current_usage is not None and baseline_usage is not None:
        delta = {field: current_usage[field] - baseline_usage[field] for field in TOKEN_FIELDS}
    return {"regressions": regressions, "token_delta_candidate_minus_baseline": delta}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    try:
        smoke = read_object(EVALS / "smoke.json")
        candidate = read_object(args.candidate)
        outcome = score(smoke, candidate)
        report = {"candidate": outcome}
        if args.baseline:
            baseline = read_object(args.baseline)
            baseline_outcome = score(smoke, baseline)
            report["baseline"] = baseline_outcome
            report["comparison"] = compare(outcome, baseline_outcome, candidate.get("environment"), baseline.get("environment"))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return 0 if outcome["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
