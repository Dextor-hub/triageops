"""Request and response shapes. The Claude backend is forced to return TriageResult too."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["access", "network", "hardware", "software", "email", "security"]
Priority = Literal["P1", "P2", "P3", "P4"]
Group = Literal["IAM Team", "Network Ops", "End User Computing", "Application Support",
                "Messaging Team", "Security Ops", "Service Desk L1"]


class TicketIn(BaseModel):
    text: str = Field(min_length=3, max_length=4000, examples=["VPN keeps dropping every 10 minutes"])
    ticket_id: str | None = None


class SuggestedFix(BaseModel):
    kb_id: str
    title: str
    text: str


class TriageResult(BaseModel):
    """What the model has to decide. Used as the structured output schema for Claude."""
    category: Category
    priority: Priority
    group: Group
    confidence: float = Field(ge=0, le=1)


class TriageResponse(TriageResult):
    ticket_id: str | None = None
    suggested_fix: SuggestedFix
    escalate: bool
    escalate_reason: str | None = None
    backend: str
    latency_ms: float
