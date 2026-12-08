import io
import json
import urllib.error

import pytest

from ahcsearch.data import DataError, DataSource


class Resp(io.BytesIO):
    def __init__(self, body, headers):
        super().__init__(body)
        self.headers = headers

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def make_opener(log, behaviour):
    def opener(req, timeout=None):
        log.append(dict(req.header_items()))
        return behaviour(req)
    return opener


def test_download_then_ttl_then_conditional_304(tmp_path):
    log = []
    clock = [1000.0]

    def ok(req):
        if req.get_header("If-none-match") == '"v1"':
            raise urllib.error.HTTPError(req.full_url, 304, "Not Modified", {}, None)
        return Resp(b'{"a":1}', {"ETag": '"v1"', "Last-Modified": "Mon, 01 Jan 2024 00:00:00 GMT"})

    ds = DataSource(base_url="https://x.test/data", cache=tmp_path, opener=make_opener(log, ok), now=lambda: clock[0])
    assert ds.read_json("index.json") == {"a": 1}
    assert len(log) == 1
    assert ds.read_json("index.json") == {"a": 1}  # fresh -> no request
    assert len(log) == 1
    clock[0] += 10 * 3600 * 24
    assert ds.read_json("index.json") == {"a": 1}  # stale -> conditional request -> 304
    assert len(log) == 2
    assert log[1]["If-none-match"] == '"v1"'
    assert log[1]["If-modified-since"].startswith("Mon, 01 Jan 2024")
    # --refresh ignores the TTL
    ds2 = DataSource(base_url="https://x.test/data", cache=tmp_path, refresh=True, opener=make_opener(log, ok), now=lambda: clock[0])
    ds2.read_json("index.json")
    assert len(log) == 3


def test_offline_falls_back_to_cache(tmp_path, capsys):
    clock = [0.0]
    good = lambda req: Resp(b'{"a":2}', {})
    DataSource(base_url="https://x.test/", cache=tmp_path, opener=make_opener([], good), now=lambda: clock[0]).read_json("f.json")

    def down(req):
        raise urllib.error.URLError("offline")

    clock[0] = 1e9
    ds = DataSource(base_url="https://x.test/", cache=tmp_path, opener=make_opener([], down), now=lambda: clock[0])
    assert ds.read_json("f.json") == {"a": 2}
    assert "キャッシュ" in capsys.readouterr().err


def test_error_without_cache(tmp_path):
    def down(req):
        raise urllib.error.URLError("offline")

    ds = DataSource(base_url="https://x.test/", cache=tmp_path, opener=make_opener([], down))
    with pytest.raises(DataError):
        ds.read_bytes("f.json")


def test_local_dir_and_env_base_url(tmp_path, monkeypatch):
    (tmp_path / "f.json").write_text(json.dumps({"z": 1}), encoding="utf-8")
    assert DataSource(local=tmp_path).read_json("f.json") == {"z": 1}
    with pytest.raises(DataError):
        DataSource(local=tmp_path).read_bytes("missing.json")
    monkeypatch.setenv("AHCSEARCH_BASE_URL", "https://env.test/d")
    assert DataSource(cache=tmp_path).base_url == "https://env.test/d/"
