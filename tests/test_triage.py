from triageops import config, kb, offline
from triageops.service import triage


def test_clear_vpn_ticket_routes_to_network():
    r = triage("VPN keeps disconnecting every 10 minutes when working from home")
    assert r["category"] == "network"
    assert r["group"] == "Network Ops"
    assert r["suggested_fix"]["kb_id"].startswith("KB-2")
    assert r["escalate"] is False


def test_phishing_goes_to_security():
    r = triage("got a phishing mail pretending to be the CEO asking for gift cards")
    assert r["group"] == "Security Ops"


def test_vague_ticket_is_escalated():
    r = triage("nothing is working, need help urgently")
    assert r["escalate"] is True
    assert r["confidence"] < config.ESCALATE_BELOW
    assert "below" in r["escalate_reason"]


def test_confidence_is_a_probability():
    p = offline.predict(offline.get_model(), "printer on 3rd floor is jammed again")
    assert 0.0 <= p["confidence"] <= 1.0
    assert p["confidence"] == min(p["head_probs"]["category"], p["head_probs"]["group"])


def test_kb_suggest_respects_category():
    art = kb.suggest("outlook not syncing", "email")
    assert art["category"] == "email"


def test_offline_is_default_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert config.use_claude() is False
    assert triage("mailbox full cannot send")["backend"] == "offline"


def test_degraded_training_hurts_routing():
    rows = offline.load_jsonl(config.DATA_DIR / "train.jsonl")
    golden = offline.load_jsonl(config.DATA_DIR / "golden.jsonl")[:30]
    bad = offline.train(rows, degrade=True)
    good = offline.get_model()
    acc = lambda m: sum(offline.predict(m, g["text"])["group"] == g["group"] for g in golden) / len(golden)  # noqa: E731
    assert acc(bad) < acc(good) - 0.2
