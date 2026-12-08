"""Optional semantic mode: embed the query with the user's own Sakura AI Engine token."""
from __future__ import annotations

import json
import math
import os
import struct
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = "https://api.ai.sakura.ad.jp/v1"
DEFAULT_MODEL = "preview/Qwen3-Embedding-4B-FP16"
TOKEN_ENV = "SAKURA_AI_ENGINE_TOKEN"
ENDPOINT_ENV = "SAKURA_AI_ENGINE_BASE_URL"


class SemanticError(RuntimeError):
    pass


def get_token(env=None) -> str:
    env = os.environ if env is None else env
    token = env.get(TOKEN_ENV, "").strip()
    if not token:
        raise SemanticError(
            f"環境変数 {TOKEN_ENV} が設定されていません。--semantic にはご自身の さくらのAI Engine のトークンが必要です。"
            f" 例: export {TOKEN_ENV}=...  (キーワード検索だけなら --semantic を外してください)"
        )
    return token


def embed_query(text: str, token: str | None = None, endpoint: str | None = None,
                model: str = DEFAULT_MODEL, opener=urllib.request.urlopen, timeout: float = 60.0) -> list[float]:
    token = token or get_token()
    base = (endpoint or os.environ.get(ENDPOINT_ENV) or DEFAULT_ENDPOINT).rstrip("/")
    req = urllib.request.Request(
        base + "/embeddings",
        data=json.dumps({"model": model, "input": text}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
        method="POST",
    )
    try:
        with opener(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:  # never include headers (they hold the token)
        raise SemanticError(f"埋め込み API がエラーを返しました (HTTP {e.code})。トークンと利用枠を確認してください。") from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise SemanticError(f"埋め込み API に接続できませんでした: {type(e).__name__}") from None
    try:
        vec = [float(x) for x in body["data"][0]["embedding"]]
    except (KeyError, IndexError, TypeError, ValueError):
        raise SemanticError("埋め込み API の応答の形式が想定と違います。") from None
    return normalise(vec)


def normalise(vec: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in vec))
    return [x / n for x in vec] if n else vec


def load_vectors(blob: bytes, dim: int) -> list[tuple[float, ...]]:
    """Decode little-endian float16 rows (struct format 'e')."""
    n = len(blob) // (2 * dim)
    if n * 2 * dim != len(blob):
        raise SemanticError("embeddings.f16.bin のサイズが embeddings_ids.json と合いません。")
    return [struct.unpack_from(f"<{dim}e", blob, i * dim * 2) for i in range(n)]


def semantic_rank(query_vec: list[float], ids: list[int], vectors) -> list[tuple[int, float]]:
    """(writeup_id, cosine) best first. Doc vectors are stored L2-normalised."""
    if vectors and len(query_vec) != len(vectors[0]):
        raise SemanticError(f"次元が合いません (query {len(query_vec)} / documents {len(vectors[0])})。")
    sims = [(wid, sum(a * b for a, b in zip(query_vec, v))) for wid, v in zip(ids, vectors)]
    sims.sort(key=lambda t: (-t[1], t[0]))
    return sims
