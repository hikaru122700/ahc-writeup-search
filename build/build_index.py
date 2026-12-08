"""Build the public data files under docs/data from the private corpus.

Only derived, AI-generated summary fields are published. Write-up bodies
(writeups.parquet body_text and anything else) are never read here.

Usage (needs numpy + pandas + pyarrow):
    python build/build_index.py --data D:/kaggle/ahc_solutions/data --out docs/data
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

SCHEMA_VERSION = 1
SIMILAR_K = 5
MAX_FIELD_CHARS = 1500  # safety limit: nothing body-sized may be published

# Columns allowed into index.json (whitelist; everything else is dropped).
LIST_FIELDS = ["problem_class", "approach", "key_ideas", "neighborhoods", "speedups", "tags"]
TEXT_FIELDS = [
    "contest_id", "contest_title", "end_date", "kind", "problem_ja", "objective",
    "score_type", "input_size", "author", "url", "ja_title", "summary_ja",
    "evaluation_method", "what_made_difference",
]
BOOL_FIELDS = ["is_official", "rank_known", "is_top10", "interactive", "randomness",
               "is_solution_writeup", "llm_ok"]


def _clean(v):
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, np.generic):
        return _clean(v.item())
    return v


def _as_list(v) -> list[str]:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return []
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return [v]
    return [str(x) for x in list(v)]


def _text(v) -> str:
    v = _clean(v)
    return "" if v is None else str(v)


def _bool(v):
    v = _clean(v)
    return None if v is None else bool(v)


def _truncate(s: str) -> str:
    return s if len(s) <= MAX_FIELD_CHARS else s[: MAX_FIELD_CHARS - 1] + "…"


def make_records(corpus: pd.DataFrame) -> list[dict]:
    records = []
    for row in corpus.to_dict("records"):
        rec: dict = {"writeup_id": int(row["writeup_id"])}
        for k in TEXT_FIELDS:
            rec[k] = _truncate(_text(row.get(k)))
        rank = _clean(row.get("final_or_author_rank"))
        rec["rank"] = int(rank) if rank is not None else None
        for k in BOOL_FIELDS:
            rec[k] = _bool(row.get(k))
        for k in LIST_FIELDS:
            rec[k] = [_truncate(x) for x in _as_list(row.get(k))]
        dh = _clean(row.get("duration_hours"))
        rec["duration_hours"] = float(dh) if dh is not None else None
        tl = _clean(row.get("time_limit"))
        rec["time_limit"] = float(tl) if tl is not None else None
        records.append(rec)
    records.sort(key=lambda r: (r["contest_id"], r["rank"] is None, r["rank"] or 0, r["writeup_id"]))
    return records


def make_contests(records: list[dict], contests_df: pd.DataFrame) -> list[dict]:
    meta = {r["contest_id"]: r for r in contests_df.to_dict("records")}
    by_contest: dict[str, list[dict]] = {}
    for r in records:
        by_contest.setdefault(r["contest_id"], []).append(r)
    out = []
    for cid in sorted(by_contest):
        rs = by_contest[cid]
        m = meta.get(cid, {})
        first = rs[0]
        classes = sorted({c for r in rs for c in r["problem_class"]})
        out.append({
            "contest_id": cid,
            "title": first["contest_title"] or _text(m.get("title")),
            "kind": first["kind"] or _text(m.get("kind")),
            "start_jst": _text(m.get("start_jst")),
            "end_date": first["end_date"],
            "duration_hours": first["duration_hours"],
            "problem_ja": next((r["problem_ja"] for r in rs if r["problem_ja"]), ""),
            "objective": next((r["objective"] for r in rs if r["objective"]), ""),
            "score_type": next((r["score_type"] for r in rs if r["score_type"]), ""),
            "input_size": next((r["input_size"] for r in rs if r["input_size"]), ""),
            "time_limit": next((r["time_limit"] for r in rs if r["time_limit"] is not None), None),
            "classes": classes,
            "interactive": next((r["interactive"] for r in rs if r["interactive"] is not None), None),
            "randomness": next((r["randomness"] for r in rs if r["randomness"] is not None), None),
            "writeup_ids": [r["writeup_id"] for r in rs],
            "n_writeups": len(rs),
            "n_solution_writeups": sum(1 for r in rs if r["is_solution_writeup"]),
            "has_official": any(r["is_official"] for r in rs),
            "has_top10": any(r["rank"] is not None and r["rank"] <= 10 for r in rs),
        })
    return out


def make_similar(records: list[dict], emb: np.ndarray, ids: list[int], k: int = SIMILAR_K):
    """Top-k cosine neighbours among solution write-ups. Returns (similar, normalised emb)."""
    norm = emb / np.clip(np.linalg.norm(emb, axis=1, keepdims=True), 1e-12, None)
    sol = {r["writeup_id"] for r in records if r["is_solution_writeup"]}
    cand = np.array([i for i, w in enumerate(ids) if w in sol])
    sims = norm @ norm[cand].T
    similar: dict[str, list] = {}
    for i, wid in enumerate(ids):
        s = sims[i].copy()
        s[cand == i] = -2.0  # drop self
        top = [j for j in np.argsort(-s, kind="stable") if cand[j] != i][:k]
        similar[str(wid)] = [[int(ids[cand[j]]), round(float(s[j]), 4)] for j in top]
    return similar, norm


def make_stats(records: list[dict]) -> dict:
    base = [r for r in records if r["is_solution_writeup"] and r["llm_ok"]]
    approaches = sorted({a for r in base for a in r["approach"]})

    def share(rs):
        n = len(rs)
        return {"n": n, "counts": {a: sum(1 for r in rs if a in r["approach"]) for a in approaches},
                "share": {a: (sum(1 for r in rs if a in r["approach"]) / n if n else 0.0) for a in approaches}}

    ranked = [r for r in base if r["rank"] is not None]
    groups = {
        "overall": share(base),
        "short": share([r for r in base if r["kind"] == "short"]),
        "long": share([r for r in base if r["kind"] == "long"]),
        "rank_le_10": share([r for r in ranked if r["rank"] <= 10]),
        "rank_gt_10": share([r for r in ranked if r["rank"] > 10]),
    }
    classes = sorted({c for r in base for c in r["problem_class"]})
    class_table = {c: share([r for r in base if c in r["problem_class"]]) for c in classes}
    return {
        "counts": {
            "writeups": len(records),
            "solution_writeups": sum(1 for r in records if r["is_solution_writeup"]),
            "summarised": len(base),
            "contests": len({r["contest_id"] for r in records}),
            "short_writeups": sum(1 for r in records if r["kind"] == "short"),
            "long_writeups": sum(1 for r in records if r["kind"] == "long"),
            "official_writeups": sum(1 for r in records if r["is_official"]),
            "rank_known": sum(1 for r in records if r["rank"] is not None),
        },
        "approaches": approaches,
        "groups": groups,
        "class_by_approach": class_table,
    }


def write_json(path: Path, obj, compact=True):
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":") if compact else None,
                               indent=None if compact else 1), encoding="utf-8")


def build(data_dir: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    corpus = pd.read_parquet(data_dir / "corpus.parquet")
    contests_df = pd.read_parquet(data_dir / "contests.parquet")
    emb = np.load(data_dir / "embeddings.npy").astype(np.float32)
    ids = [int(x) for x in np.load(data_dir / "embeddings_ids.npy", allow_pickle=True)]
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    head = {"schema_version": SCHEMA_VERSION, "generated_at": generated}

    records = make_records(corpus)
    write_json(out_dir / "index.json", {**head, "count": len(records), "records": records})
    contests = make_contests(records, contests_df)
    write_json(out_dir / "contests.json", {**head, "count": len(contests), "contests": contests})
    similar, norm = make_similar(records, emb, ids)
    write_json(out_dir / "similar.json", {**head, "k": SIMILAR_K, "similar": similar})
    (out_dir / "embeddings.f16.bin").write_bytes(norm.astype("<f2").tobytes())
    write_json(out_dir / "embeddings_ids.json",
               {**head, "dim": int(norm.shape[1]), "dtype": "float16-le", "ids": ids})
    write_json(out_dir / "stats.json", {**head, **make_stats(records)})
    return {"records": len(records), "contests": len(contests), "embedded": len(ids)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="D:/kaggle/ahc_solutions/data")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "docs" / "data"))
    a = ap.parse_args()
    print(build(Path(a.data), Path(a.out)))


if __name__ == "__main__":
    main()
