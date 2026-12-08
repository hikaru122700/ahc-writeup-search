# AHC 解説検索 (ahc-writeup-search)

AtCoder Heuristic Contest (AHC) の解説記事 (公式の解説と参加者のブログ記事、75 コンテスト・525 件) を、AI が日本語で要約して項目 (手法・近傍・高速化・問題の種類など) に整理した索引と、その検索サイト・コマンドです。サーバーは不要で、すべて静的ファイルです。

- サイト: https://hikaru122700.github.io/ahc-writeup-search/ (公開後の予定の URL。差し替えてください)
- データ: `docs/data/*.json` (そのまま公開され、`curl` で取れます)
- コマンド: `ahcsearch` (Python 標準ライブラリだけで動きます)

## サイトの機能

- 検索語を日本語 2 文字ずつ + 英数字の単語に分けて、語の珍しさで順位を付けます (題名・要約・工夫・近傍・高速化・タグ・問題文が対象)。検索は手元のブラウザの中だけで動きます。
- 絞り込み: 短期 / 長期、順位 (10 位以内・50 位以内)、公式 / 参加者、手法 (複数)、問題の種類 (複数)、インタラクティブ。並べ替え: 関連度・順位・コンテスト番号。解法ではない記事は既定で隠します。
- 検索語と絞り込みは URL に入るので、そのまま共有できます。コンテストごとのページ (`#/contest/ahc046`)、統計のページがあります。

ローカルで試す: `python -m http.server -d docs 8000` を実行して http://localhost:8000/ を開きます。

## コマンドのインストール

```bash
pip install git+https://github.com/hikaru122700/ahc-writeup-search
# または、インストールせずに実行
uvx --from git+https://github.com/hikaru122700/ahc-writeup-search ahcsearch search "焼きなましの近傍"
```

初回はデータ (約 1 MB) をダウンロードして、ユーザーのキャッシュ用ディレクトリに保存します。以後は 24 時間ごとに ETag / Last-Modified で更新を確認します (`--refresh` で今すぐ確認、オフラインならキャッシュを使います)。

## 使い方

```bash
ahcsearch search "焼きなましの近傍の工夫" -k 5
ahcsearch search "ビームサーチ 評価関数" --kind short --max-rank 50 --no-official
ahcsearch search "推定" --interactive --approach 焼きなまし法 --class graph
ahcsearch search "" --max-rank 10 --sort rank --json | jq '.results[].url'
ahcsearch contest ahc046            # 問題の概要と、そのコンテストの解説を順位順に
ahcsearch similar 188               # 似ている解説 (事前に計算した近傍 5 件)
ahcsearch stats                     # 手法の割合 (全体・短期・長期・上位 10 位以内など)
```

どのコマンドにも `--json` (JSON で出力)、`--base-url URL` (環境変数 `AHCSEARCH_BASE_URL` でも可)、`--local DIR` (このリポジトリの `docs/data` を直接読む) があります。

### 意味検索 (任意)

自分の さくらのAI Engine のトークンを使い、検索語を `preview/Qwen3-Embedding-4B-FP16` で埋め込んで、公開している文書ベクトルとの近さで探します。トークンは環境変数だけから読み、表示も保存もしません。

```bash
export SAKURA_AI_ENGINE_TOKEN=...      # ご自身のトークン
ahcsearch search "近傍を小さく保ったまま差分評価で高速化" --semantic
ahcsearch search "近傍を小さく保ったまま差分評価で高速化" --hybrid   # キーワード検索と順位を混ぜる
```

### curl と jq だけで使う

```bash
BASE=https://hikaru122700.github.io/ahc-writeup-search/data
curl -s $BASE/index.json | jq -r '.records[] | select(.rank != null and .rank <= 10 and (.approach | index("焼きなまし法"))) | "\(.contest_id)\t\(.rank)位\t\(.ja_title)\t\(.url)"'
curl -s $BASE/index.json | jq '.records | map(select(.neighborhoods | length > 0)) | length'
```

## データの注意

- 要約は gpt-oss-120b (さくらのAI Engine) が公開記事から自動で作りました。**誤りを含むことがあります。必ず原文を確認してください。**
- 順位は AtCoder の結果ページ・公式の解説ページから取ったものです。記事に書かれた順位と食い違う場合があります。順位が不明のものは `rank` が `null` です。
- 提出したプログラムと得点は含みません。記事の本文も含まず、原文へのリンクだけを載せています。
- 掲載の取り下げや訂正は、このリポジトリの Issue でお知らせください。

## ファイルの構成

| 場所 | 内容 |
|---|---|
| `build/build_index.py` | 非公開のコーパスから `docs/data` を作る (許可した項目だけを出力) |
| `docs/` | 静的サイト (GitHub Pages の公開元。ビルド不要) |
| `docs/data/` | `index.json` `contests.json` `similar.json` `stats.json` `embeddings.f16.bin` `embeddings_ids.json` |
| `src/ahcsearch/` | コマンド (標準ライブラリのみ) |
| `tests/` | pytest。`docs/js/search-core.js` と Python の順位が一致することも node で確認 |

データを作り直す: `python build/build_index.py --data <コーパスのディレクトリ>` (numpy, pandas, pyarrow が必要)。
テスト: `pip install pytest && pytest`。

## ライセンス

コード: MIT (`LICENSE`)。要約文は AI による生成物で、原文の著作権はそれぞれの書き手に帰属します。要約は検索のための索引であり、原文の代わりにはなりません。
