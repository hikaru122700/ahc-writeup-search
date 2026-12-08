from ahcsearch.bm25 import build_index
from ahcsearch.filters import Filters, passes
from ahcsearch.search import keyword_search, reciprocal_rank_fusion


def ids(rows):
    return [r["writeup_id"] for r, _ in rows]


def run(records, q="", **f):
    return ids(keyword_search(build_index(records), records, q, Filters(**f)))


def test_hide_non_solution_by_default(records):
    assert 4 not in run(records)
    assert 4 in run(records, include_non_solution=True)


def test_kind_rank_official(records):
    assert run(records, kind="long") == [1]
    assert run(records, max_rank=10) == [1]
    assert run(records, max_rank=50) == [2, 1] or set(run(records, max_rank=50)) == {1, 2}
    assert run(records, official=True) == [2]
    assert set(run(records, official=False)) == {1, 3}


def test_approach_and_class_any_of(records):
    assert set(run(records, approaches=["焼きなまし法", "ビームサーチ"])) == {1, 2}
    assert run(records, classes=["graph", "interactive"]) in ([3, 1], [1, 3]) or set(run(records, classes=["graph", "interactive"])) == {1, 3}


def test_interactive(records):
    assert run(records, interactive=True) == [3]
    assert 3 not in run(records, interactive=False)


def test_query_with_filter(records):
    assert run(records, "評価関数", kind="short") == [2]
    assert run(records, "評価関数", kind="long") == []


def test_empty_query_sorted_newest_contest_first(records):
    assert run(records) == [3, 2, 1]


def test_rank_sort_unknown_last(records):
    rows = keyword_search(build_index(records), records, "", Filters(), "rank")
    assert ids(rows) == [1, 2, 3]


def test_passes_direct(records):
    assert passes(records[0], Filters(max_rank=3))
    assert not passes(records[2], Filters(max_rank=3))


def test_rrf():
    fused = reciprocal_rank_fusion([1, 2, 3], [3, 1])
    assert [w for w, _ in fused][:2] == [1, 3]
