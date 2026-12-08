"""BM25 over weighted fields, identical to docs/js/search-core.js."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .tokenize import tokenize, unique_tokens

K1 = 1.2
B = 0.75

# Insertion order matters: it fixes the floating-point summation order (same as the JS side).
FIELD_WEIGHTS = {
    "ja_title": 3.0,
    "tags": 2.0,
    "key_ideas": 2.0,
    "neighborhoods": 2.0,
    "approach": 1.5,
    "speedups": 1.5,
    "summary_ja": 1.0,
    "problem_ja": 0.3,
}


def field_text(rec: dict, name: str) -> str:
    v = rec.get(name)
    if isinstance(v, list):
        return "\n".join(str(x) for x in v)
    return "" if v is None else str(v)


@dataclass
class Index:
    docs: list = field(default_factory=list)  # list of (tf dict, length)
    df: dict = field(default_factory=dict)
    n: int = 0
    avgdl: float = 0.0


def build_index(records: list[dict]) -> Index:
    idx = Index()
    total = 0.0
    for rec in records:
        tf: dict[str, float] = {}
        length = 0.0
        for name, w in FIELD_WEIGHTS.items():
            for tok in tokenize(field_text(rec, name)):
                tf[tok] = tf.get(tok, 0.0) + w
                length += w
        for tok in tf:
            idx.df[tok] = idx.df.get(tok, 0) + 1
        idx.docs.append((tf, length))
        total += length
    idx.n = len(records)
    idx.avgdl = total / idx.n if idx.n else 0.0
    return idx


def bm25(idx: Index, query: str) -> list[tuple[int, float]]:
    """(record index, score) for every record with a non-zero score, unordered."""
    terms = unique_tokens(query)
    idf = [math.log(1 + (idx.n - idx.df.get(t, 0) + 0.5) / (idx.df.get(t, 0) + 0.5)) for t in terms]
    hits = []
    for i, (tf, length) in enumerate(idx.docs):
        norm = K1 * (1 - B + B * length / idx.avgdl)
        score = 0.0
        for t, w in zip(terms, idf):
            f = tf.get(t)
            if f:
                score += w * f * (K1 + 1) / (f + norm)
        if score > 0:
            hits.append((i, score))
    return hits
