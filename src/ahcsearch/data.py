"""Download and cache the published data files (ETag / Last-Modified revalidation)."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE_URL = "https://hikaru122700.github.io/ahc-writeup-search/data/"
BASE_URL_ENV = "AHCSEARCH_BASE_URL"
DEFAULT_TTL_SECONDS = 24 * 3600
USER_AGENT = "ahcsearch/0.1 (+https://github.com/hikaru122700/ahc-writeup-search)"


def cache_dir() -> Path:
    if os.name == "nt":
        root = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(root) / "ahcsearch" / "Cache"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "ahcsearch"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "ahcsearch"


class DataError(RuntimeError):
    pass


class DataSource:
    """Reads data files from a local directory or from a base URL with a disk cache."""

    def __init__(self, base_url: str | None = None, local: str | os.PathLike | None = None,
                 cache: Path | None = None, refresh: bool = False,
                 ttl: float = DEFAULT_TTL_SECONDS, opener=urllib.request.urlopen, now=time.time):
        self.local = Path(local) if local else None
        self.base_url = (base_url or os.environ.get(BASE_URL_ENV) or DEFAULT_BASE_URL)
        if not self.base_url.endswith("/"):
            self.base_url += "/"
        self.cache = Path(cache) if cache else cache_dir()
        self.refresh = refresh
        self.ttl = ttl
        self.opener = opener
        self.now = now

    # -- public -------------------------------------------------------
    def read_bytes(self, name: str) -> bytes:
        if self.local:
            path = self.local / name
            if not path.is_file():
                raise DataError(f"{path} が見つかりません。")
            return path.read_bytes()
        return self._cached(name)

    def read_json(self, name: str):
        try:
            return json.loads(self.read_bytes(name).decode("utf-8"))
        except ValueError as e:
            raise DataError(f"{name} を JSON として読めませんでした: {e}") from None

    # -- cache --------------------------------------------------------
    def _paths(self, name: str):
        base = self.cache / self._slug()
        return base / name, base / (name + ".meta.json")

    def _slug(self) -> str:
        return "".join(c if c.isalnum() else "_" for c in self.base_url)[-80:]

    def _cached(self, name: str) -> bytes:
        body_path, meta_path = self._paths(name)
        meta = {}
        if body_path.is_file() and meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except ValueError:
                meta = {}
        fresh = bool(meta) and (self.now() - meta.get("checked_at", 0)) < self.ttl
        if body_path.is_file() and fresh and not self.refresh:
            return body_path.read_bytes()

        headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
        if body_path.is_file() and meta:
            if meta.get("etag"):
                headers["If-None-Match"] = meta["etag"]
            if meta.get("last_modified"):
                headers["If-Modified-Since"] = meta["last_modified"]
        req = urllib.request.Request(self.base_url + name, headers=headers)
        try:
            with self.opener(req, timeout=60) as resp:
                body = resp.read()
                info = resp.headers
                new_meta = {"etag": info.get("ETag"), "last_modified": info.get("Last-Modified"),
                            "checked_at": self.now()}
        except urllib.error.HTTPError as e:
            if e.code == 304 and body_path.is_file():
                meta["checked_at"] = self.now()
                meta_path.write_text(json.dumps(meta), encoding="utf-8")
                return body_path.read_bytes()
            return self._fallback(name, body_path, f"HTTP {e.code}")
        except (urllib.error.URLError, OSError) as e:
            return self._fallback(name, body_path, type(e).__name__)
        body_path.parent.mkdir(parents=True, exist_ok=True)
        body_path.write_bytes(body)
        meta_path.write_text(json.dumps(new_meta), encoding="utf-8")
        return body

    def _fallback(self, name: str, body_path: Path, why: str) -> bytes:
        if body_path.is_file():
            print(f"警告: {name} の更新確認に失敗しました ({why})。キャッシュを使います。", file=sys.stderr)
            return body_path.read_bytes()
        raise DataError(f"{self.base_url}{name} を取得できませんでした ({why})。"
                        f" --base-url / --local か環境変数 {BASE_URL_ENV} を確認してください。")


class Corpus:
    """Lazily loaded view over the data files."""

    def __init__(self, source: DataSource):
        self.source = source
        self._index = None

    @property
    def records(self) -> list[dict]:
        return self.index_doc["records"]

    @property
    def index_doc(self) -> dict:
        if self._index is None:
            self._index = self.source.read_json("index.json")
            if self._index.get("schema_version") != 1:
                raise DataError("index.json の schema_version が未対応です。ahcsearch を更新してください。")
        return self._index

    def by_id(self) -> dict[int, dict]:
        return {r["writeup_id"]: r for r in self.records}
