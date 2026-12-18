"""Build the README scorecard badges from evals/results.json.

Writes two things:
  - badges/*.json in shields.io "endpoint" format (usable once the repo is public:
    https://img.shields.io/endpoint?url=<raw github url of the json>)
  - static shields.io badge URLs between the BADGES markers in README.md, which
    work right away because the numbers are baked into the URL.

CI reruns this after the eval and commits the result on main.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
START, END = "<!-- BADGES:START -->", "<!-- BADGES:END -->"


def badge_data(results: dict, gate: dict) -> list[dict]:
    h = results["headline"]
    acc = h["routing_accuracy"]
    acc_color = "brightgreen" if acc >= gate["min_routing_accuracy"] + 0.05 else (
        "yellow" if acc >= gate["min_routing_accuracy"] else "red")
    p95 = h["p95_latency_ms"]
    p95_color = "brightgreen" if p95 <= gate["max_p95_latency_ms"] / 2 else (
        "yellow" if p95 <= gate["max_p95_latency_ms"] else "red")
    return [
        {"file": "routing_accuracy", "label": "routing accuracy", "message": f"{acc * 100:.1f}%", "color": acc_color},
        {"file": "p95_latency", "label": "p95 latency", "message": f"{p95:.0f} ms", "color": p95_color},
        {"file": "cost", "label": "cost per 1k tickets", "message": f"Rs {h['cost_rs_per_1k']:g}", "color": "blue"},
        {"file": "escalation", "label": "escalated to human", "message": f"{h['escalation_rate'] * 100:.0f}%",
         "color": "lightgrey"},
    ]


def static_url(b: dict) -> str:
    def esc(s: str) -> str:
        return quote(s.replace("-", "--").replace("_", "__"), safe="")
    return f"https://img.shields.io/badge/{esc(b['label'])}-{esc(b['message'])}-{b['color']}"


def main() -> int:
    results = json.loads((ROOT / "evals" / "results.json").read_text())
    gate = json.loads((ROOT / "evals" / "gate.json").read_text())
    badges = badge_data(results, gate)
    (ROOT / "badges").mkdir(exist_ok=True)
    for b in badges:
        payload = {"schemaVersion": 1, "label": b["label"], "message": b["message"], "color": b["color"]}
        (ROOT / "badges" / f"{b['file']}.json").write_text(json.dumps(payload, indent=2) + "\n")

    block = START + "\n" + "\n".join(f"![{b['label']}]({static_url(b)})" for b in badges) + "\n" + END
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    if START not in text:
        print("README has no badge markers, skipped README update", file=sys.stderr)
        return 0
    new = re.sub(re.escape(START) + r".*?" + re.escape(END), block, text, flags=re.S)
    readme.write_text(new, encoding="utf-8")
    print("\n".join(f"{b['label']}: {b['message']}" for b in badges))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
