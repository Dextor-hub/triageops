import json
from pathlib import Path

from evals.check_gate import check
from evals.run import percentile
from scripts.make_badges import badge_data, static_url

ROOT = Path(__file__).resolve().parent.parent
GATE = json.loads((ROOT / "evals" / "gate.json").read_text())


def _results(acc, esc=0.2, p95=50):
    return {"headline": {"routing_accuracy": acc, "category_accuracy": 0.95, "escalation_rate": esc,
                         "p95_latency_ms": p95, "cost_rs_per_1k": 0.0}}


def test_gate_passes_good_model():
    assert check(_results(0.9), GATE) == []


def test_gate_fails_low_routing_accuracy():
    fails = check(_results(0.5), GATE)
    assert any("routing accuracy" in f for f in fails)


def test_gate_fails_slow_or_escalating_model():
    assert check(_results(0.9, esc=0.9, p95=5000), GATE)


def test_percentile():
    assert percentile([1, 2, 3, 4, 5], 0.5) == 3
    assert percentile([10], 0.95) == 10


def test_badges_follow_results():
    b = {x["file"]: x for x in badge_data(_results(0.874), GATE)}
    assert b["routing_accuracy"]["message"] == "87.4%"
    assert "img.shields.io/badge/" in static_url(b["cost"])
