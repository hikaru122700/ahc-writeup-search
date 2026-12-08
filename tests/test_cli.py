import json

from ahcsearch import cli


def test_search_json_and_text(real_index, capsys, tmp_path):
    from conftest import DATA
    assert cli.main(["search", "ビームサーチ", "--local", str(DATA), "--json", "-k", "3", "--kind", "short"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["count"] == 3 and all(r["kind"] == "short" for r in out["results"])
    assert cli.main(["search", "焼きなまし", "--local", str(DATA), "-k", "2"]) == 0
    assert "焼きなまし" in capsys.readouterr().out


def test_contest_similar_stats(real_index, capsys):
    from conftest import DATA
    assert cli.main(["contest", "ahc046", "--local", str(DATA), "--json"]) == 0
    c = json.loads(capsys.readouterr().out)
    assert c["contest"]["contest_id"] == "ahc046" and c["writeups"]
    wid = c["writeups"][0]["writeup_id"]
    assert cli.main(["similar", str(wid), "--local", str(DATA), "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["similar"]) == 5
    assert cli.main(["stats", "--local", str(DATA)]) == 0
    assert "焼きなまし法" in capsys.readouterr().out
