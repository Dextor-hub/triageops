"""Fail (exit 1) if the eval results break any threshold in evals/gate.json.

CI runs this right after evals/run.py. A pull request that makes routing worse
than the threshold turns the check red.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent


def check(results: dict, gate: dict) -> list[str]:
    h = results["headline"]
    failures = []
    if h["routing_accuracy"] < gate["min_routing_accuracy"]:
        failures.append(f"routing accuracy {h['routing_accuracy']:.3f} < {gate['min_routing_accuracy']}")
    if h["category_accuracy"] < gate["min_category_accuracy"]:
        failures.append(f"category accuracy {h['category_accuracy']:.3f} < {gate['min_category_accuracy']}")
    if h["escalation_rate"] > gate["max_escalation_rate"]:
        failures.append(f"escalation rate {h['escalation_rate']:.3f} > {gate['max_escalation_rate']}")
    if h["p95_latency_ms"] > gate["max_p95_latency_ms"]:
        failures.append(f"p95 latency {h['p95_latency_ms']} ms > {gate['max_p95_latency_ms']} ms")
    return failures


def main() -> int:
    results = json.loads(Path(os.getenv("TRIAGEOPS_RESULTS", EVAL_DIR / "results.json")).read_text())
    gate = json.loads((EVAL_DIR / "gate.json").read_text())
    failures = check(results, gate)
    if failures:
        print("EVAL GATE FAILED")
        for f in failures:
            print("  -", f)
        return 1
    print(f"EVAL GATE PASSED (routing accuracy {results['headline']['routing_accuracy']:.3f} "
          f">= {gate['min_routing_accuracy']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
