"""FastAPI app. Run with: uvicorn triageops.main:app --port 8050"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import __version__, config, kb, offline, store
from .jsonlog import log_event
from .schemas import TicketIn, TriageResponse
from .service import triage

state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the model and build the KB index now. Without this the first real
    # request paid for both and took ~180 ms instead of ~25 ms.
    offline.predict(offline.get_model(), "warm up")
    kb.suggest("warm up")
    state["db"] = store.connect()
    log_event("startup", backend="claude" if config.use_claude() else "offline", version=__version__)
    yield
    state["db"].close()


app = FastAPI(title="TriageOps", version=__version__, lifespan=lifespan,
              description="Service desk ticket triage: category, priority, group, KB fix and an escalation flag.")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "backend": "claude" if config.use_claude() else "offline",
            "escalate_below": config.ESCALATE_BELOW, "degraded_model": config.DEGRADE}


@app.post("/triage", response_model=TriageResponse)
def triage_ticket(ticket: TicketIn) -> dict:
    result = triage(ticket.text, ticket.ticket_id)
    store.save(state["db"], ticket.text, result)
    log_event("triage", ticket_id=ticket.ticket_id, category=result["category"], priority=result["priority"],
              group=result["group"], confidence=result["confidence"], kb_id=result["suggested_fix"]["kb_id"],
              escalate=result["escalate"], backend=result["backend"], latency_ms=result["latency_ms"],
              text_chars=len(ticket.text))
    return result


@app.get("/triage/recent")
def recent(limit: int = 20) -> list[dict]:
    return store.recent(state["db"], limit)
