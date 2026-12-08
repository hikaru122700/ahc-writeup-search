import json
import sys
from pathlib import Path

import pytest

SRC = Path("D:/kaggle/ahc_solutions/data")
ROOT = Path(__file__).resolve().parent.parent


def test_published_files_have_no_body_text(real_index):
    """No long fields, and no 200-char slice of any write-up body appears in published JSON."""
    for r in real_index["records"]:
        for k, v in r.items():
            vals = v if isinstance(v, list) else [v]
            for x in vals:
                if isinstance(x, str):
                    assert len(x) <= 1500, (r["writeup_id"], k)
    allowed = {"writeup_id", "contest_id", "contest_title", "end_date", "kind", "duration_hours", "problem_ja",
               "objective", "score_type", "problem_class", "input_size", "interactive", "randomness", "time_limit",
               "author", "rank", "rank_known", "is_official", "is_top10", "url", "ja_title", "summary_ja", "approach",
               "key_ideas", "neighborhoods", "speedups", "evaluation_method", "what_made_difference", "tags",
               "is_solution_writeup", "llm_ok"}
    assert set(real_index["records"][0]) == allowed
    assert real_index["schema_version"] == 1 and real_index["generated_at"]


def test_no_writeup_body_substring_in_published_json(real_index):
    pd = pytest.importorskip("pandas")
    if not (SRC / "writeups.parquet").exists():
        pytest.skip("source data not available")
    bodies = pd.read_parquet(SRC / "writeups.parquet", columns=["body_text"])["body_text"].dropna().tolist()
    blob = "".join((ROOT / "docs" / "data" / n).read_text(encoding="utf-8")
                   for n in ["index.json", "contests.json", "stats.json", "similar.json"])
    for body in bodies:
        for start in range(0, max(len(body) - 200, 0), 100):
            assert body[start:start + 200] not in blob


def test_build_pipeline_small(tmp_path):
    np = pytest.importorskip("numpy")
    pd = pytest.importorskip("pandas")
    sys.path.insert(0, str(ROOT / "build"))
    import build_index as bi

    row = lambda i, c, **k: dict(writeup_id=i, contest_id=c, contest_title="T " + c, end_date="2024-01-01", kind="short",
                                 duration_hours=4.0, problem_ja="問題", objective="maximize", score_type="absolute",
                                 problem_class=np.array(["graph"]), input_size="n", interactive=False, randomness=True,
                                 time_limit=2.0, author="a", url="https://e/%d" % i, final_or_author_rank=float(i),
                                 rank_known=True, is_official=False, is_top10=True, ja_title="t", summary_ja="s",
                                 approach=np.array(["焼きなまし法"]), key_ideas=np.array(["x" * 5000]), neighborhoods=np.array([]),
                                 speedups=np.array([]), evaluation_method="e", what_made_difference="w",
                                 tags=np.array(["t"]), llm_ok=True, is_solution_writeup=True,
                                 body_text="SECRET BODY", section="s", **k)
    corpus = pd.DataFrame([row(1, "ahc001"), row(2, "ahc001"), row(3, "ahc002")])
    d = tmp_path / "src"
    d.mkdir()
    corpus.to_parquet(d / "corpus.parquet")
    pd.DataFrame([dict(contest_id="ahc001", title="x", start_jst="s", kind="short")]).to_parquet(d / "contests.parquet")
    np.save(d / "embeddings.npy", np.random.default_rng(0).normal(size=(3, 8)).astype("float32"))
    np.save(d / "embeddings_ids.npy", np.array([1, 2, 3]))
    out = tmp_path / "out"
    bi.build(d, out)
    text = (out / "index.json").read_text(encoding="utf-8")
    assert "SECRET BODY" not in text and "body_text" not in text
    recs = json.loads(text)["records"]
    assert all(len(x) <= 1500 for r in recs for x in r["key_ideas"])  # truncated
    sim = json.loads((out / "similar.json").read_text(encoding="utf-8"))["similar"]
    assert len(sim["1"]) == 2 and all(w != 1 for w, _ in sim["1"])
    assert (out / "embeddings.f16.bin").stat().st_size == 3 * 8 * 2
    assert json.loads((out / "contests.json").read_text(encoding="utf-8"))["count"] == 2
    stats = json.loads((out / "stats.json").read_text(encoding="utf-8"))
    assert stats["groups"]["overall"]["share"]["焼きなまし法"] == 1.0


def test_embedding_vectors_are_normalised():
    import struct
    p = ROOT / "docs" / "data"
    if not (p / "embeddings.f16.bin").exists():
        pytest.skip("not built")
    meta = json.loads((p / "embeddings_ids.json").read_text(encoding="utf-8"))
    blob = (p / "embeddings.f16.bin").read_bytes()
    assert len(blob) == len(meta["ids"]) * meta["dim"] * 2
    v = struct.unpack_from(f"<{meta['dim']}e", blob, 0)
    assert abs(sum(x * x for x in v) - 1.0) < 1e-2
