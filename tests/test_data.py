import json

from data.generate import KB, generate
from triageops.config import DATA_DIR
from triageops.offline import load_jsonl


def test_split_sizes_and_no_overlap():
    train = load_jsonl(DATA_DIR / "train.jsonl")
    golden = load_jsonl(DATA_DIR / "golden.jsonl")
    assert len(train) == 240 and len(golden) == 60
    assert not {t["id"] for t in train} & {g["id"] for g in golden}


def test_generator_is_deterministic():
    assert generate(seed=7, n=20) == generate(seed=7, n=20)


def test_every_ticket_kb_id_exists():
    ids = {a["id"] for a in KB}
    for t in load_jsonl(DATA_DIR / "tickets.jsonl"):
        assert t["kb_id"] in ids


def test_committed_kb_matches_generator():
    with open(DATA_DIR / "kb.json", encoding="utf-8") as f:
        assert json.load(f) == KB
