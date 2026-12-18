"""Run the golden-set eval and write evals/results.json.

    python evals/run.py              # offline backend (always), Claude too if a key is set
    TRIAGEOPS_DEGRADE=1 python evals/run.py   # deliberately broken model, gate should fail

Metrics: accuracy per head, per-class F1, escalation rate, accuracy on the
tickets the agent would auto-route, p50/p95 latency, and Rs per 1k tickets.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sklearn.metrics import accuracy_score, f1_score  # noqa: E402

from triageops import config, offline  # noqa: E402
from triageops.service import triage  # noqa: E402

EVAL_DIR = ROOT / "evals"


def percentile(values: list[float], q: float) -> float:
    vals = sorted(values)
    if not vals:
        return 0.0
    k = (len(vals) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def score(golden: list[dict], preds: list[dict]) -> dict:
    out = {"n": len(golden)}
    for head in ("category", "priority", "group"):
        y_true = [g[head] for g in golden]
        y_pred = [p[head] for p in preds]
        labels = sorted(set(y_true) | set(y_pred))
        f1s = f1_score(y_true, y_pred, labels=labels, average=None, zero_division=0)
        out[head] = {
            "accuracy": round(accuracy_score(y_true, y_pred), 4),
            "macro_f1": round(f1_score(y_true, y_pred, average="macro", zero_division=0), 4),
            "per_class_f1": {lab: round(float(f), 4) for lab, f in zip(labels, f1s)},
        }
    esc = [p["escalate"] for p in preds]
    auto = [(g, p) for g, p in zip(golden, preds) if not p["escalate"]]
    out["routing_accuracy"] = out["group"]["accuracy"]
    out["escalation_rate"] = round(sum(esc) / len(esc), 4)
    out["auto_routed"] = len(auto)
    out["auto_routed_accuracy"] = round(sum(g["group"] == p["group"] for g, p in auto) / len(auto), 4) if auto else None
    out["kb_match_rate"] = round(sum(g["kb_id"] == p["suggested_fix"]["kb_id"] for g, p in zip(golden, preds)) / len(golden), 4)
    lat = [p["latency_ms"] for p in preds]
    out["latency_ms"] = {"p50": round(percentile(lat, 0.5), 2), "p95": round(percentile(lat, 0.95), 2),
                         "max": round(max(lat), 2)}
    return out


def claude_cost_estimate(golden: list[dict]) -> dict:
    """Estimate Rs per 1k tickets for the Claude path from list prices. Not a measured bill."""
    from triageops.claude_backend import SYSTEM_PROMPT
    from triageops.schemas import TriageResult

    pricing = json.loads((EVAL_DIR / "pricing.json").read_text())
    p = pricing[config.CLAUDE_MODEL]
    schema_chars = len(json.dumps(TriageResult.model_json_schema()))
    avg_ticket_chars = statistics.mean(len(g["text"]) for g in golden)
    # about 4 characters per token for English text; structured output adds the schema to the prompt
    in_tok = (len(SYSTEM_PROMPT) + schema_chars + avg_ticket_chars) / 4 + 30
    # JSON answer is ~40 tokens; Opus 5.5 always thinks a little even at low effort, so allow 150
    out_tok = 150
    usd_per_ticket = in_tok / 1e6 * p["input_usd_per_mtok"] + out_tok / 1e6 * p["output_usd_per_mtok"]
    return {
        "label": "ESTIMATE from published list prices, not measured",
        "model": config.CLAUDE_MODEL,
        "assumed_input_tokens": round(in_tok),
        "assumed_output_tokens": out_tok,
        "usd_per_1k": round(usd_per_ticket * 1000, 3),
        "rs_per_1k": round(usd_per_ticket * 1000 * pricing["usd_to_inr"], 2),
        "usd_to_inr": pricing["usd_to_inr"],
        "prices_checked_on": pricing["checked_on"],
    }


def run_backend(golden: list[dict], backend: str) -> list[dict]:
    if backend == "offline":
        offline.get_model()
        triage(golden[0]["text"], backend="offline")  # warm up so the first call does not skew p95
    return [triage(g["text"], g["id"], backend=backend) for g in golden]


def main() -> int:
    golden = offline.load_jsonl(config.DATA_DIR / "golden.jsonl")
    results = {"golden_set": "data/golden.jsonl", "escalate_below": config.ESCALATE_BELOW,
               "degraded_model": config.DEGRADE, "backends": {}}

    preds = run_backend(golden, "offline")
    off = score(golden, preds)
    off["cost_rs_per_1k"] = 0.0
    off["cost_note"] = "runs locally, no API cost"
    results["backends"]["offline"] = off

    if os.getenv("ANTHROPIC_API_KEY"):
        cpreds = run_backend(golden, "claude")
        c = score(golden, cpreds)
        pricing = json.loads((EVAL_DIR / "pricing.json").read_text())[config.CLAUDE_MODEL]
        used_in = sum(p["usage"]["input_tokens"] for p in cpreds)
        used_out = sum(p["usage"]["output_tokens"] for p in cpreds)
        usd = used_in / 1e6 * pricing["input_usd_per_mtok"] + used_out / 1e6 * pricing["output_usd_per_mtok"]
        inr = json.loads((EVAL_DIR / "pricing.json").read_text())["usd_to_inr"]
        c["cost_rs_per_1k"] = round(usd / len(cpreds) * 1000 * inr, 2)
        c["cost_note"] = "from measured token usage x list price"
        results["backends"]["claude"] = c
    else:
        results["backends"]["claude"] = {"status": "not run", "reason": "ANTHROPIC_API_KEY not set",
                                         "cost_estimate": claude_cost_estimate(golden)}

    # headline numbers used by the gate and the README badges
    results["headline"] = {
        "backend": "offline",
        "routing_accuracy": off["routing_accuracy"],
        "category_accuracy": off["category"]["accuracy"],
        "escalation_rate": off["escalation_rate"],
        "p95_latency_ms": off["latency_ms"]["p95"],
        "cost_rs_per_1k": off["cost_rs_per_1k"],
    }
    out_path = Path(os.getenv("TRIAGEOPS_RESULTS", EVAL_DIR / "results.json"))
    out_path.write_text(json.dumps(results, indent=2))
    h = results["headline"]
    print(f"routing acc {h['routing_accuracy']:.3f} | category acc {h['category_accuracy']:.3f} | "
          f"escalation {h['escalation_rate']:.3f} | p95 {h['p95_latency_ms']} ms | Rs {h['cost_rs_per_1k']}/1k")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
