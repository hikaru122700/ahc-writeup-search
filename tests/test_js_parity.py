"""The site's JavaScript and the CLI must rank identically. Needs node and docs/data/index.json."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from ahcsearch.bm25 import build_index
from ahcsearch.filters import Filters
from ahcsearch.search import keyword_search

ROOT = Path(__file__).resolve().parent.parent
QUERIES = ["焼きなましの近傍の工夫", "ビームサーチの評価関数", "インタラクティブ 推定", "Dijkstra 山登り", "ahc046", "木"]
CASES = [(q, None, {}) for q in QUERIES] + [
    ("焼きなまし 近傍", {"kind": "short", "maxRank": 50}, {"kind": "short", "max_rank": 50}),
    ("評価関数", {"approaches": ["ビームサーチ"], "official": False}, {"approaches": ["ビームサーチ"], "official": False}),
]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("query,js_f,py_f", CASES)
def test_same_top10(real_index, query, js_f, py_f):
    records = real_index["records"]
    py = keyword_search(build_index(records), records, query, Filters(**py_f))[:10]
    out = subprocess.run(["node", str(ROOT / "tests" / "js_search.js"), str(ROOT / "docs" / "data" / "index.json"),
                          query, json.dumps(js_f or {})], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    js = json.loads(out)
    assert [r["writeup_id"] for r, _ in py] == [w for w, _ in js]
    for (_, s), (_, js_s) in zip(py, js):
        assert s == pytest.approx(js_s, abs=1e-6)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_tokenizer_parity():
    from ahcsearch.tokenize import tokenize
    texts = ["焼きなましの近傍", "Beam Search ＡＨＣ０４６", "ｶﾀｶﾅ木と", "2-opt SA、近傍"]
    code = ("const C=require('./docs/js/search-core.js');"
            "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(t=>C.tokenize(t))));")
    out = subprocess.run(["node", "-e", code, json.dumps(texts)], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", check=True).stdout
    assert json.loads(out) == [tokenize(t) for t in texts]
