"""Tokenizer identical to docs/js/search-core.js (keep both in sync)."""
from __future__ import annotations

import re
import unicodedata

TOKEN_RE = re.compile("[a-z0-9]+|[぀-ゟ゠-ヿ㐀-䶿一-鿿]+")
_HIRAGANA = re.compile("^[぀-ゟ]$")


def normalize(text) -> str:
    return unicodedata.normalize("NFKC", "" if text is None else str(text)).lower()


def tokenize(text) -> list[str]:
    """ASCII words as-is, CJK runs as character bigrams (a lone non-hiragana char is a unigram)."""
    out: list[str] = []
    for run in TOKEN_RE.findall(normalize(text)):
        if ord(run[0]) < 128:
            out.append(run)
        elif len(run) == 1:
            if not _HIRAGANA.match(run):
                out.append(run)
        else:
            out.extend(run[j : j + 2] for j in range(len(run) - 1))
    return out


def unique_tokens(query) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for t in tokenize(query):
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out
