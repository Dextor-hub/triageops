"""Offline classifier: TF-IDF features + calibrated logistic regression.

One shared vectoriser, three heads (category, priority, group). Each head is
wrapped in CalibratedClassifierCV so predict_proba is closer to a real
probability, which matters because escalation depends on it.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import joblib
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion

from .config import DATA_DIR, DEGRADE, MODEL_PATH

HEADS = ("category", "priority", "group")


def load_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _features() -> FeatureUnion:
    return FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1, lowercase=True)),
        # character n-grams make it tolerant to typos like "outlok" or "pasword"
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=2)),
    ])


def train(rows: list[dict], degrade: bool = False, seed: int = 0) -> dict:
    texts = [r["text"] for r in rows]
    labels = {h: [r[h] for r in rows] for h in HEADS}
    if degrade:
        # Scramble most of the routing labels. Gives a model that "works" but routes badly,
        # which is the kind of regression the CI gate exists to catch.
        rng = random.Random(seed)
        groups = labels["group"]
        idx = [i for i in range(len(groups)) if rng.random() < 0.7]
        shuffled = [groups[i] for i in idx]
        rng.shuffle(shuffled)
        for i, g in zip(idx, shuffled):
            groups[i] = g
    feats = _features()
    X = feats.fit_transform(texts)
    heads = {}
    for h in HEADS:
        base = LogisticRegression(C=8.0, max_iter=2000, class_weight="balanced")
        clf = CalibratedClassifierCV(base, method="sigmoid", cv=3)
        clf.fit(X, labels[h])
        heads[h] = clf
    return {"features": feats, "heads": heads, "degraded": degrade}


def predict(model: dict, text: str) -> dict:
    X = model["features"].transform([text])
    out = {}
    probs = {}
    for h, clf in model["heads"].items():
        p = clf.predict_proba(X)[0]
        i = int(p.argmax())
        out[h] = str(clf.classes_[i])
        probs[h] = float(p[i])
    # Routing confidence: the weaker of category and group. Priority is left out
    # on purpose, a wrong priority is cheaper than a wrong queue.
    out["confidence"] = round(min(probs["category"], probs["group"]), 4)
    out["head_probs"] = {k: round(v, 4) for k, v in probs.items()}
    return out


def train_and_save(path: Path = MODEL_PATH, degrade: bool = DEGRADE) -> dict:
    rows = load_jsonl(DATA_DIR / "train.jsonl")
    model = train(rows, degrade=degrade)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, path)
    return model


_cached: dict | None = None


def get_model() -> dict:
    """Load the saved model, training one first if it does not exist yet."""
    global _cached
    if _cached is not None and _cached.get("degraded") == DEGRADE:
        return _cached
    if MODEL_PATH.exists():
        model = joblib.load(MODEL_PATH)
        if model.get("degraded") != DEGRADE:
            model = train_and_save()
    else:
        model = train_and_save()
    _cached = model
    return model
