import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# keep test runs away from the real db and log
os.environ.setdefault("TRIAGEOPS_DB_PATH", str(ROOT / ".pytest_cache" / "test.db"))
os.environ.setdefault("TRIAGEOPS_LOG_PATH", str(ROOT / ".pytest_cache" / "test_log.jsonl"))
os.environ.pop("ANTHROPIC_API_KEY", None)
