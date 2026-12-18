"""Optional Claude backend. Only used when TRIAGEOPS_BACKEND=claude and ANTHROPIC_API_KEY is set.

Claude gets the ticket plus the list of allowed labels and must answer in the
TriageResult schema (Pydantic structured output), so the rest of the pipeline
does not care which backend produced the answer.
"""
from __future__ import annotations

from .config import CLAUDE_MODEL
from .schemas import TriageResult

SYSTEM_PROMPT = """You triage IT service desk tickets for an Indian enterprise.
Pick exactly one category, priority and assignment group from the allowed values.

Groups:
- IAM Team: accounts, passwords that L1 cannot reset, MFA, access requests, joiners/leavers
- Network Ops: VPN, Wi-Fi, LAN, DNS, branch links
- End User Computing: laptops, docks, monitors, peripherals, OS updates, software installs
- Application Support: business apps, portals, licenses, app crashes
- Messaging Team: Outlook, Exchange, Teams, mailboxes, distribution lists
- Security Ops: phishing, malware, lost devices, suspicious logins, policy exceptions
- Service Desk L1: quick fixes L1 can close (simple password reset, printer jam, spare mouse, DL adds)

Priority: P1 = many users or business stopped, P2 = one user fully blocked or security risk,
P3 = normal, P4 = low impact or user says no rush.
confidence is your own estimate (0 to 1) that the group is right. Use below 0.5 when the
ticket is too vague to route."""

# Rough token sizes, measured from the prompt text above (about 4 chars per token)
# and kept here so evals/run.py can estimate cost without calling the API.
EST_INPUT_TOKENS = 420
EST_OUTPUT_TOKENS = 60


def classify(text: str) -> dict:
    import anthropic  # imported lazily so the offline path never needs it configured

    client = anthropic.Anthropic()
    response = client.messages.parse(
        model=CLAUDE_MODEL,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": f"Ticket:\n{text}"}],
        output_format=TriageResult,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"Claude did not return a triage result (stop_reason={response.stop_reason})")
    result = response.parsed_output.model_dump()
    result["usage"] = {"input_tokens": response.usage.input_tokens,
                       "output_tokens": response.usage.output_tokens}
    return result
