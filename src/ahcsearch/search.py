"""Keyword (BM25), semantic and hybrid search over index records."""
from __future__ import annotations

from .bm25 import Index, bm25
from .filters import Filters, passes, sort_rows

RRF_K = 60


def keyword_search(index: Index, records: list[dict], query: str, filters: Filters, sort: str | None = None):
    q = (query or "").strip()
    if q:
        rows = [(records[i], s) for i, s in bm25(index, q)]
    else:
        rows = [(r, 0.0) for r in records]
    rows = [(r, s) for r, s in rows if passes(r, filters)]
    return sort_rows(rows, sort or ("relevance" if q else "contest"))


def reciprocal_rank_fusion(*rankings: list[int], k: int = RRF_K) -> list[tuple[int, float]]:
    """rankings: lists of writeup_ids best first. Returns (id, fused score) best first."""
    score: dict[int, float] = {}
    for ranking in rankings:
        for pos, wid in enumerate(ranking):
            score[wid] = score.get(wid, 0.0) + 1.0 / (k + pos + 1)
    return sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))
