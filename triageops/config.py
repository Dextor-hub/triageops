"""Settings read from environment variables, with defaults that work offline."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = Path(os.getenv("TRIAGEOPS_DB_PATH", ROOT / "triageops.db"))
LOG_PATH = Path(os.getenv("TRIAGEOPS_LOG_PATH", ROOT / "logs" / "triage.jsonl"))

# Below this confidence the ticket goes to a human instead of being auto-routed.
ESCALATE_BELOW = float(os.getenv("TRIAGEOPS_ESCALATE_BELOW", "0.55"))

# "offline" (default) or "claude". Claude is only used if a key is present.
BACKEND = os.getenv("TRIAGEOPS_BACKEND", "offline")
CLAUDE_MODEL = os.getenv("TRIAGEOPS_CLAUDE_MODEL", "claude-opus-5-5")

# Set to 1 to train a deliberately broken model. Used to prove the CI gate fails.
DEGRADE = os.getenv("TRIAGEOPS_DEGRADE", "0") == "1"
_default_model = ROOT / "models" / ("offline_degraded.joblib" if DEGRADE else "offline.joblib")
MODEL_PATH = Path(os.getenv("TRIAGEOPS_MODEL_PATH", _default_model))


def use_claude() -> bool:
    return BACKEND == "claude" and bool(os.getenv("ANTHROPIC_API_KEY"))
