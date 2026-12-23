"""Downloaded-asset store: provenance, licence, hash, dedupe, caps.

Only safe extensions, size-capped, content-addressed by sha256 so the
same asset downloaded twice is stored once. Every asset gets a
provenance record other agents (and copyright QA) can audit.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
from pathlib import Path
from typing import Any

from .net import fetch_url

DEFAULT_ROOT = Path("data/research")
SAFE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg",
                   ".mp3", ".ogg", ".wav", ".pdf", ".txt", ".md",
                   ".json", ".csv", ".mp4", ".webm"}
MAX_ASSET_BYTES = 25 * 1024 * 1024


class ResearchStore:
    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root else DEFAULT_ROOT
        self.assets_dir = self.root / "assets"
        self.index_path = self.root / "index.jsonl"
        self.cache_dir = self.root / "cache"

    # -- provenance index -------------------------------------------------
    def _index(self) -> list[dict[str, Any]]:
        if not self.index_path.exists():
            return []
        out = []
        for line in self.index_path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return out

    def find(self, *, url: str | None = None,
             sha256: str | None = None) -> dict[str, Any] | None:
        for rec in self._index():
            if url and rec.get("source_url") == url:
                return rec
            if sha256 and rec.get("sha256") == sha256:
                return rec
        return None

    def _record(self, rec: dict[str, Any]) -> dict[str, Any]:
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.index_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        return rec

    # -- download -----------------------------------------------------------
    def download_asset(self, url: str, *, licence: str | None = None,
                       creator: str | None = None, purpose: str = "",
                       fetcher=fetch_url,
                       max_bytes: int = MAX_ASSET_BYTES) -> dict[str, Any]:
        """Download one asset under guards; dedupe by URL then by hash."""
        existing = self.find(url=url)
        if existing:
            return {**existing, "deduped": True}
        ext = Path(urllib.parse.urlsplit(url).path).suffix.lower()
        if ext not in SAFE_EXTENSIONS:
            raise ValueError(f"extension {ext!r} not allowed for download")
        got = fetcher(url, max_bytes=max_bytes)
        body: bytes = got["body"]
        digest = hashlib.sha256(body).hexdigest()
        by_hash = self.find(sha256=digest)
        if by_hash:
            return {**by_hash, "deduped": True, "also_at": url}
        name = re.sub(r"[^A-Za-z0-9_.-]+", "-",
                      Path(urllib.parse.urlsplit(url).path).name) or f"asset{ext}"
        dest = self.assets_dir / f"{digest[:12]}-{name}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        return self._record({
            "path": str(dest), "source_url": url,
            "final_url": got.get("final_url", url),
            "sha256": digest, "bytes": len(body),
            "content_type": got.get("content_type", ""),
            "licence": licence, "creator": creator, "purpose": purpose,
            "downloaded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "deduped": False,
        })

    # -- fetch cache ----------------------------------------------------------
    def cache_get(self, key: str, max_age_s: float = 6 * 3600) -> Any | None:
        path = self.cache_dir / (hashlib.sha256(key.encode()).hexdigest() + ".json")
        if not path.exists():
            return None
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            return None
        if time.time() - rec.get("ts", 0) > max_age_s:
            return None
        return rec.get("value")

    def cache_put(self, key: str, value: Any) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path = self.cache_dir / (hashlib.sha256(key.encode()).hexdigest() + ".json")
        path.write_text(json.dumps({"ts": time.time(), "value": value}),
                        encoding="utf-8")
