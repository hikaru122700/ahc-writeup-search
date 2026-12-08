"""Command line interface: ahcsearch search | contest | similar | stats."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .bm25 import build_index
from .data import Corpus, DataError, DataSource
from .filters import Filters, passes
from .search import keyword_search, reciprocal_rank_fusion
from . import semantic as sem

SITE_LINK = "https://atcoder.jp/contests/{}/editorial"


def add_common(p: argparse.ArgumentParser):
    p.add_argument("--base-url", help="データの配信元 URL (既定: 公開サイト。環境変数 AHCSEARCH_BASE_URL でも指定可)")
    p.add_argument("--local", metavar="DIR", help="ダウンロードせず、このディレクトリ (docs/data) を読む")
    p.add_argument("--refresh", action="store_true", help="キャッシュの有効期限を無視して更新を確認する")
    p.add_argument("--json", action="store_true", help="JSON で出力する")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ahcsearch", description="AtCoder Heuristic Contest 解説の検索 (AI 要約のコーパス)")
    ap.add_argument("--version", action="version", version=f"ahcsearch {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="キーワード検索 (BM25)。--semantic で意味検索")
    s.add_argument("query", nargs="?", default="")
    s.add_argument("-k", type=int, default=10, help="表示件数 (既定 10)")
    s.add_argument("--kind", choices=["short", "long"])
    s.add_argument("--max-rank", type=int, metavar="N", help="順位が N 位以内のものだけ")
    s.add_argument("--approach", action="append", default=[], help="手法で絞る (複数指定は どれか)")
    s.add_argument("--class", dest="classes", action="append", default=[], help="問題の種類で絞る (複数指定は どれか)")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--official", dest="official", action="store_true", default=None)
    g.add_argument("--no-official", dest="official", action="store_false")
    s.add_argument("--interactive", dest="interactive", action="store_true", default=None, help="インタラクティブ問題のみ")
    s.add_argument("--include-non-solution", action="store_true", help="解法ではない記事も含める")
    s.add_argument("--sort", choices=["relevance", "rank", "contest"])
    s.add_argument("--semantic", action="store_true", help="意味検索 (環境変数 SAKURA_AI_ENGINE_TOKEN が必要)")
    s.add_argument("--hybrid", action="store_true", help="--semantic と BM25 を RRF で混ぜる")
    add_common(s)

    c = sub.add_parser("contest", help="コンテストの概要と解説一覧")
    c.add_argument("contest_id")
    add_common(c)

    m = sub.add_parser("similar", help="似ている解説 (埋め込みの近傍。事前計算)")
    m.add_argument("writeup_id", type=int)
    add_common(m)

    t = sub.add_parser("stats", help="手法の割合などの統計")
    add_common(t)
    return ap


# -- output helpers ---------------------------------------------------
def rank_label(r: dict) -> str:
    if r.get("is_official"):
        return "公式"
    return f"{r['rank']}位" if r.get("rank") is not None else "順位不明"


def kind_label(k: str) -> str:
    return {"short": "短期", "long": "長期"}.get(k, k)


def format_record(r: dict, score: float | None = None, i: int | None = None) -> str:
    head = f"{i}. " if i else ""
    sc = f"  [score {score:.3f}]" if score is not None else ""
    lines = [f"{head}[{r['writeup_id']}] {r['contest_id']} {r['contest_title']} ({kind_label(r['kind'])}) "
             f"/ {rank_label(r)} / {r['author']}{sc}",
             f"   {r['ja_title']}"]
    if r.get("approach"):
        lines.append("   手法: " + "、".join(r["approach"]))
    for ln in (r.get("summary_ja") or "").splitlines():
        lines.append("   " + ln)
    lines.append("   " + r["url"])
    return "\n".join(lines)


def public_record(r: dict, score=None) -> dict:
    out = dict(r)
    if score is not None:
        out["score"] = round(score, 6)
    return out


def emit(args, payload, text: str):
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(text)


# -- commands ---------------------------------------------------------
def cmd_search(args, corpus: Corpus) -> int:
    records = corpus.records
    f = Filters(kind=args.kind, max_rank=args.max_rank, official=args.official,
                interactive=args.interactive, approaches=args.approach, classes=args.classes,
                include_non_solution=args.include_non_solution)
    if (args.semantic or args.hybrid) and not args.query.strip():
        raise SystemExit("エラー: --semantic / --hybrid には検索語が必要です。")
    if args.semantic or args.hybrid:
        rows = semantic_search(args, corpus, f)
    else:
        rows = keyword_search(build_index(records), records, args.query, f, args.sort)
    rows = rows[: max(args.k, 0)]
    emit(args, {"query": args.query, "count": len(rows), "results": [public_record(r, s) for r, s in rows]},
         "\n\n".join(format_record(r, s if args.query.strip() else None, i) for i, (r, s) in enumerate(rows, 1))
         or "該当する解説がありません。")
    return 0


def semantic_search(args, corpus: Corpus, f: Filters):
    source = corpus.source
    token = sem.get_token()  # fail early with a clear message, before any download
    meta = source.read_json("embeddings_ids.json")
    vectors = sem.load_vectors(source.read_bytes("embeddings.f16.bin"), meta["dim"])
    qvec = sem.embed_query(args.query, token=token)
    by_id = corpus.by_id()
    sims = [(wid, s) for wid, s in sem.semantic_rank(qvec, meta["ids"], vectors)
            if wid in by_id and passes(by_id[wid], f)]
    if not args.hybrid:
        return [(by_id[w], s) for w, s in sims]
    kw = keyword_search(build_index(corpus.records), corpus.records, args.query, f, "relevance")
    fused = reciprocal_rank_fusion([w for w, _ in sims], [r["writeup_id"] for r, _ in kw])
    return [(by_id[w], s) for w, s in fused]


def cmd_contest(args, corpus: Corpus) -> int:
    cid = args.contest_id.lower()
    contests = corpus.source.read_json("contests.json")["contests"]
    c = next((x for x in contests if x["contest_id"] == cid), None)
    if not c:
        known = ", ".join(x["contest_id"] for x in contests[:3]) + " ..."
        raise SystemExit(f"エラー: コンテスト {cid} は見つかりません (例: {known})。")
    by_id = corpus.by_id()
    ws = sorted((by_id[w] for w in c["writeup_ids"]),
                key=lambda r: (r["rank"] is None, r["rank"] or 0, r["writeup_id"]))
    text = [f"{c['contest_id']} {c['title']} ({kind_label(c['kind'])}, {c['end_date']}, {c['duration_hours']} 時間)",
            f"問題の種類: {'、'.join(c['classes'])}  / 入力: {c['input_size']}  / 制限時間: {c['time_limit']} 秒",
            c["problem_ja"], f"公式の解説: {SITE_LINK.format(cid)}", ""]
    text += [format_record(r) for r in ws]
    emit(args, {"contest": c, "writeups": ws}, "\n".join(text))
    return 0


def cmd_similar(args, corpus: Corpus) -> int:
    by_id = corpus.by_id()
    if args.writeup_id not in by_id:
        raise SystemExit(f"エラー: writeup_id {args.writeup_id} は見つかりません。")
    sim = corpus.source.read_json("similar.json")["similar"].get(str(args.writeup_id), [])
    rows = [(by_id[w], s) for w, s in sim if w in by_id]
    emit(args, {"writeup_id": args.writeup_id, "similar": [public_record(r, s) for r, s in rows]},
         "基準: " + format_record(by_id[args.writeup_id]) + "\n\n" +
         ("\n\n".join(format_record(r, s, i) for i, (r, s) in enumerate(rows, 1)) or "似ている解説の情報がありません。"))
    return 0


def cmd_stats(args, corpus: Corpus) -> int:
    st = corpus.source.read_json("stats.json")
    lines = ["件数: " + "、".join(f"{k}={v}" for k, v in st["counts"].items()), "", "手法の割合 (その手法を含む解説の割合)"]
    names = list(st["groups"])
    lines.append("  " + "手法".ljust(22) + "".join(n.rjust(12) for n in names))
    for a in st["approaches"]:
        lines.append("  " + a.ljust(20) + "".join(f"{st['groups'][n]['share'][a] * 100:11.1f}%" for n in names))
    lines.append("  " + "解説の数".ljust(18) + "".join(str(st["groups"][n]["n"]).rjust(12) for n in names))
    emit(args, st, "\n".join(lines))
    return 0


COMMANDS = {"search": cmd_search, "contest": cmd_contest, "similar": cmd_similar, "stats": cmd_stats}


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    corpus = Corpus(DataSource(base_url=args.base_url, local=args.local, refresh=args.refresh))
    try:
        return COMMANDS[args.cmd](args, corpus)
    except (DataError, sem.SemanticError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0
