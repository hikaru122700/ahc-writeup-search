import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "data"


def rec(i, **kw):
    base = dict(writeup_id=i, contest_id="ahc001", contest_title="T", end_date="2021-01-01", kind="short",
                problem_ja="", author="a", url="https://example.com/%d" % i, rank=None, is_official=False,
                interactive=False, is_solution_writeup=True, ja_title="", summary_ja="", approach=[],
                problem_class=[], key_ideas=[], neighborhoods=[], speedups=[], tags=[])
    base.update(kw)
    return base


@pytest.fixture()
def records():
    return [
        rec(1, ja_title="焼きなまし法の近傍設計", neighborhoods=["2点スワップ", "挿入"], approach=["焼きなまし法"],
            rank=3, kind="long", problem_class=["graph"], contest_id="ahc010"),
        rec(2, ja_title="ビームサーチの評価関数", summary_ja="ビームサーチで探索", approach=["ビームサーチ"],
            rank=40, problem_class=["grid/puzzle"], contest_id="ahc020", is_official=True),
        rec(3, ja_title="山登り法 greedy", tags=["Greedy", "ahc030"], approach=["山登り法"], interactive=True,
            problem_class=["interactive"], contest_id="ahc030"),
        rec(4, ja_title="感想", is_solution_writeup=False, rank=1),
    ]


@pytest.fixture(scope="session")
def real_index():
    p = DATA / "index.json"
    if not p.exists():
        pytest.skip("docs/data/index.json not built")
    return json.loads(p.read_text(encoding="utf-8"))
