"""Shadow mode: run the agent next to the human dispatcher without acting on its output.

For each golden ticket we record what the human routed it to and what the agent
would have routed it to. There is no real dispatcher here, so the human routing
is SIMULATED: the true group, with about 12% of tickets misrouted the way a busy
L1 dispatcher tends to (mostly dumping them back on Service Desk L1 or a
neighbouring team). The final label in the data is treated as ground truth.

Writes shadow/shadow_log.jsonl and shadow/summary.json.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from triageops import config, offline  # noqa: E402
from triageops.service import triage  # noqa: E402

NEIGHBOUR = {
    "IAM Team": "Service Desk L1", "Network Ops": "End User Computing", "End User Computing": "Service Desk L1",
    "Application Support": "End User Computing", "Messaging Team": "Application Support",
    "Security Ops": "IAM Team", "Service Desk L1": "End User Computing",
}


def simulated_human(true_group: str, rng: random.Random) -> str:
    r = rng.random()
    if r < 0.07:
        return NEIGHBOUR[true_group]
    if r < 0.12:
        return "Service Desk L1" if true_group != "Service Desk L1" else "IAM Team"
    return true_group


def main() -> None:
    rng = random.Random(2024)
    golden = offline.load_jsonl(config.DATA_DIR / "golden.jsonl")
    rows = []
    for g in golden:
        r = triage(g["text"], g["id"])
        rows.append({"id": g["id"], "text": g["text"], "true_group": g["group"],
                     "human_group": simulated_human(g["group"], rng), "agent_group": r["group"],
                     "agent_confidence": r["confidence"], "agent_escalate": r["escalate"]})
    n = len(rows)
    agree = sum(r["human_group"] == r["agent_group"] for r in rows)
    summary = {
        "n": n,
        "agreement_rate": round(agree / n, 4),
        "human_accuracy": round(sum(r["human_group"] == r["true_group"] for r in rows) / n, 4),
        "agent_accuracy": round(sum(r["agent_group"] == r["true_group"] for r in rows) / n, 4),
        "agreement_when_agent_confident": None,
        "note": "human routing is simulated (12% misroute rate), see shadow/run_shadow.py",
    }
    confident = [r for r in rows if not r["agent_escalate"]]
    if confident:
        summary["agreement_when_agent_confident"] = round(
            sum(r["human_group"] == r["agent_group"] for r in confident) / len(confident), 4)
    out = Path(__file__).parent
    with open(out / "shadow_log.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
