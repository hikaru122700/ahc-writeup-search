import io
import json
import struct
import urllib.error

import pytest

from ahcsearch import cli
from ahcsearch import semantic as sem


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_missing_token_is_clear_error(monkeypatch):
    monkeypatch.delenv(sem.TOKEN_ENV, raising=False)
    with pytest.raises(sem.SemanticError) as e:
        sem.get_token()
    assert sem.TOKEN_ENV in str(e.value)


def test_embed_query_request_shape_and_no_token_leak():
    seen = {}

    def opener(req, timeout=None):
        seen["url"] = req.full_url
        seen["auth"] = req.get_header("Authorization")
        seen["body"] = json.loads(req.data)
        return Resp(json.dumps({"data": [{"embedding": [3.0, 4.0]}]}).encode())

    v = sem.embed_query("焼きなまし", token="SECRET", opener=opener)
    assert seen["url"] == "https://api.ai.sakura.ad.jp/v1/embeddings"
    assert seen["body"] == {"model": "preview/Qwen3-Embedding-4B-FP16", "input": "焼きなまし"}
    assert seen["auth"] == "Bearer SECRET"
    assert v == pytest.approx([0.6, 0.8])


def test_http_error_does_not_leak_token():
    def opener(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {"Authorization": "Bearer SECRET"}, None)

    with pytest.raises(sem.SemanticError) as e:
        sem.embed_query("x", token="SECRET", opener=opener)
    assert "SECRET" not in str(e.value) and "401" in str(e.value)


def test_vectors_roundtrip_and_ranking():
    vecs = [[1.0, 0.0], [0.0, 1.0], [0.6, 0.8]]
    blob = b"".join(struct.pack("<2e", *v) for v in vecs)
    loaded = sem.load_vectors(blob, 2)
    ranked = sem.semantic_rank([0.0, 1.0], [10, 11, 12], loaded)
    assert [w for w, _ in ranked] == [11, 12, 10]
    with pytest.raises(sem.SemanticError):
        sem.load_vectors(blob + b"\x00", 2)


def test_cli_semantic_end_to_end_mocked(tmp_path, monkeypatch, records, capsys):
    (tmp_path / "index.json").write_text(json.dumps({"schema_version": 1, "records": records}), encoding="utf-8")
    ids = [r["writeup_id"] for r in records]
    vecs = [[1, 0, 0], [0, 1, 0], [0, 0, 1], [0.6, 0.8, 0]]
    (tmp_path / "embeddings.f16.bin").write_bytes(b"".join(struct.pack("<3e", *v) for v in vecs))
    (tmp_path / "embeddings_ids.json").write_text(json.dumps({"dim": 3, "ids": ids}), encoding="utf-8")
    monkeypatch.setenv(sem.TOKEN_ENV, "SECRET")
    monkeypatch.setattr(sem, "embed_query", lambda text, token=None, **kw: [0.0, 1.0, 0.0])
    assert cli.main(["search", "何か", "--semantic", "--local", str(tmp_path), "--json", "-k", "2"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["results"][0]["writeup_id"] == 2  # exact cosine match
    assert cli.main(["search", "ビームサーチ", "--hybrid", "--local", str(tmp_path), "--json"]) == 0
    assert "SECRET" not in capsys.readouterr().out


def test_cli_semantic_without_token(tmp_path, monkeypatch, records, capsys):
    (tmp_path / "index.json").write_text(json.dumps({"schema_version": 1, "records": records}), encoding="utf-8")
    monkeypatch.delenv(sem.TOKEN_ENV, raising=False)
    assert cli.main(["search", "x", "--semantic", "--local", str(tmp_path)]) == 2
    assert sem.TOKEN_ENV in capsys.readouterr().err
