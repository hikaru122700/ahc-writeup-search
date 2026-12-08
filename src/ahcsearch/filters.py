"""Filters and sorting identical to docs/js/search-core.js."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Filters:
    kind: Optional[str] = None  # "short" | "long" | None
    max_rank: Optional[int] = None
    official: Optional[bool] = None
    interactive: Optional[bool] = None
    approaches: list = field(default_factory=list)  # any-of
    classes: list = field(default_factory=list)  # any-of
    include_non_solution: bool = False


def passes(rec: dict, f: Filters) -> bool:
    if not f.include_non_solution and not rec.get("is_solution_writeup"):
        return False
    if f.kind and f.kind != "all" and rec.get("kind") != f.kind:
        return False
    rank = rec.get("rank")
    if f.max_rank is not None and (rank is None or rank > f.max_rank):
        return False
    if f.official is True and not rec.get("is_official"):
        return False
    if f.official is False and rec.get("is_official"):
        return False
    if f.interactive is True and rec.get("interactive") is not True:
        return False
    if f.interactive is False and rec.get("interactive") is True:
        return False
    if f.approaches and not any(a in rec.get("approach", []) for a in f.approaches):
        return False
    if f.classes and not any(c in rec.get("problem_class", []) for c in f.classes):
        return False
    return True


def rank_key(rec: dict) -> float:
    r = rec.get("rank")
    return float("inf") if r is None else r


def contest_number(rec: dict) -> int:
    m = re.search(r"(\d+)$", rec.get("contest_id", ""))
    return int(m.group(1)) if m else 0


def sort_rows(rows: list[tuple[dict, float]], mode: str) -> list[tuple[dict, float]]:
    """rows: (record, score). Same ordering as the JS comparator."""
    def key(row):
        rec, score = row
        if mode == "relevance":
            return (-score, rank_key(rec), rec["writeup_id"])
        if mode == "rank":
            return (rank_key(rec), rec["writeup_id"])
        return (-contest_number(rec), rank_key(rec), rec["writeup_id"])  # "contest": newest first

    return sorted(rows, key=key)
