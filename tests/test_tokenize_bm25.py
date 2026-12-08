from ahcsearch.bm25 import bm25, build_index
from ahcsearch.tokenize import tokenize, unique_tokens


def test_cjk_bigrams():
    assert tokenize("焼きなまし") == ["焼き", "きな", "なま", "まし"]


def test_ascii_words_lowercase_and_fullwidth():
    assert tokenize("Beam Search ＡＨＣ０４６") == ["beam", "search", "ahc046"]


def test_single_char_run():
    assert tokenize("木 と の") == ["木"]  # hiragana unigram dropped, kanji kept


def test_mixed_and_punct():
    assert tokenize("SA、近傍(2-opt)") == ["sa", "近傍", "2", "opt"]


def test_halfwidth_katakana_normalised():
    assert tokenize("ｶﾀｶﾅ") == ["カタ", "タカ", "カナ"]


def test_unique_tokens_keeps_order():
    assert unique_tokens("近傍 近傍 abc") == ["近傍", "abc"]


def test_bm25_ranks_title_match_first(records):
    idx = build_index(records)
    hits = sorted(bm25(idx, "焼きなまし 近傍"), key=lambda h: -h[1])
    assert hits[0][0] == 0
    assert all(s > 0 for _, s in hits)


def test_bm25_no_match_and_empty(records):
    idx = build_index(records)
    assert bm25(idx, "zzzqqq") == []
    assert bm25(idx, "") == []


def test_bm25_ascii_tag_match(records):
    idx = build_index(records)
    assert [i for i, _ in bm25(idx, "greedy")] == [2]
