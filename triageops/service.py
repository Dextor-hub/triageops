"""The triage step itself: classify, attach a KB fix, decide whether a human should look."""
from __future__ import annotations

import time

from . import config, kb, offline


def triage(text: str, ticket_id: str | None = None, backend: str | None = None) -> dict:
    backend = backend or ("claude" if config.use_claude() else "offline")
    start = time.perf_counter()
    if backend == "claude":
        from . import claude_backend
        pred = claude_backend.classify(text)
    else:
        pred = offline.predict(offline.get_model(), text)
    article = kb.suggest(text, pred["category"])
    latency_ms = (time.perf_counter() - start) * 1000

    escalate = pred["confidence"] < config.ESCALATE_BELOW
    return {
        "ticket_id": ticket_id,
        "category": pred["category"],
        "priority": pred["priority"],
        "group": pred["group"],
        "confidence": round(float(pred["confidence"]), 4),
        "suggested_fix": {"kb_id": article["id"], "title": article["title"], "text": article["fix"]},
        "escalate": escalate,
        "escalate_reason": f"confidence {pred['confidence']:.2f} below {config.ESCALATE_BELOW}" if escalate else None,
        "backend": backend,
        "latency_ms": round(latency_ms, 2),
        "usage": pred.get("usage"),
    }
