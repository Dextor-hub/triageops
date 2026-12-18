import json

from fastapi.testclient import TestClient

from triageops import config
from triageops.main import app


def test_health_and_triage_and_log():
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        r = client.post("/triage", json={"text": "outlook keeps asking for password again and again", "ticket_id": "X1"})
        assert r.status_code == 200
        body = r.json()
        for key in ("category", "priority", "group", "confidence", "suggested_fix", "escalate", "latency_ms"):
            assert key in body
        assert body["suggested_fix"]["kb_id"].startswith("KB-")
        recent = client.get("/triage/recent?limit=1").json()
        assert recent[0]["ticket_id"] == "X1"
    last = config.LOG_PATH.read_text(encoding="utf-8").strip().splitlines()[-1]
    rec = json.loads(last)
    assert rec["event"] == "triage" and rec["ticket_id"] == "X1"


def test_rejects_empty_text():
    with TestClient(app) as client:
        assert client.post("/triage", json={"text": ""}).status_code == 422
