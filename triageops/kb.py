"""Pick the closest KB article for a ticket using TF-IDF cosine similarity."""
from __future__ import annotations

import json
from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from .config import DATA_DIR


@lru_cache(maxsize=1)
def load_kb() -> list[dict]:
    with open(DATA_DIR / "kb.json", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _index():
    kb = load_kb()
    docs = [f"{a['title']} {a['title']} {a['fix']}" for a in kb]
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
    matrix = vec.fit_transform(docs)
    return vec, matrix


def suggest(text: str, category: str | None = None) -> dict:
    """Best matching article, restricted to the predicted category when there is one."""
    kb = load_kb()
    vec, matrix = _index()
    scores = linear_kernel(vec.transform([text]), matrix).ravel()
    best_i, best_s = None, -1.0
    for i, art in enumerate(kb):
        if category and art["category"] != category:
            continue
        if scores[i] > best_s:
            best_i, best_s = i, scores[i]
    if best_i is None:  # unknown category, fall back to global best
        best_i = int(scores.argmax())
    return kb[best_i]
