"""Train the offline model on data/train.jsonl and save it to models/."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from triageops import config, offline  # noqa: E402

if __name__ == "__main__":
    offline.train_and_save()
    print(f"saved {config.MODEL_PATH} (degraded={config.DEGRADE})")
