"""Cross-post the content platform's own Instagram reels to Facebook and
Threads (25 Dec 2026). Until now only the guides repo's reels were
cross-posted. Reads published reels from publication_history.json, the
committed MP4 under output/storage/<content_id>/, and the exact Instagram
caption from the Graph API; reuses guides_crosspost's publishers, caption
rules and registry, so nothing is posted twice and failures are handled the
same way. Dry-run unless CROSSPOST_ENABLED=true.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from content_platform.crosspost import guides_crosspost as gx
from content_platform.crosspost.graph import GraphError, request

RAW = "https://raw.githubusercontent.com/dataaimentor/dataaimentor-content-platform/main"
KEYWORD_LINE = re.compile(r"Comment ([A-Z0-9]{3,15})\b")


def recent_reels(root: Path, days: int = 2, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    events = json.loads((root / "data/registry/publication_history.json").read_text()).get("events", [])
    out = []
    for e in events:
        if e.get("format") != "reel" or e.get("final_status") != "published":
            continue
        try:
            when = datetime.fromisoformat(str(e.get("actual_execution_timestamp")))
        except ValueError:
            continue
        if now - when > timedelta(days=days):
            continue
        mp4s = sorted((root / "output/storage" / e["content_id"]).glob("reel_*.mp4"))
        if mp4s:
            out.append({**e, "mp4": mp4s[0].relative_to(root).as_posix()})
    return out


def ig_caption(media_id: str) -> str:
    token = os.getenv("META_ACCESS_TOKEN", "")
    if not token:
        return ""
    try:
        return request("GET", f"https://graph.facebook.com/v27.0/{media_id}?fields=caption"
                              f"&access_token={token}", timeout=30).get("caption", "")
    except GraphError:
        return ""


def run(root: Path = Path("."), registry_path="data/crosspost/registry.json", dry_run=True):
    reg, results = gx.Registry(registry_path), []
    for e in recent_reels(root):
        tag = f"cp-{e['content_id']}"
        caption = ig_caption(e.get("instagram_media_id", ""))
        m = KEYWORD_LINE.search(caption or "")
        keyword = m.group(1) if m else None
        mp4 = f"{RAW}/{e['mp4']}"
        for platform, fn, env in (
                ("facebook", gx.publish_facebook, ("FB_PAGE_ID", "FB_PAGE_ACCESS_TOKEN")),
                ("threads", gx.publish_threads, ("THREADS_USER_ID", "THREADS_ACCESS_TOKEN"))):
            prev = reg.load().get(f"{tag}:{platform}")
            if prev and not gx._retryable(prev):
                results.append((tag, platform, "already-done")); continue
            if not caption:
                results.append((tag, platform, "no caption yet")); continue
            # Owner rule (25 Dec): no other account is tagged or mentioned.
            from content_platform.community.auto_reply import mention_free
            text = gx.adapt_caption(mention_free(caption), keyword, platform)
            if dry_run or not all(os.getenv(x) for x in env):
                results.append((tag, platform, f"dry-run/no-secrets: {text[:60]}")); continue
            if not prev and not reg.claim(tag, platform):
                results.append((tag, platform, "claimed-elsewhere")); continue
            try:
                res = fn(mp4, text, os.getenv(env[0]), os.getenv(env[1]))
                res.update({"tag": tag, "keyword": keyword})
            except GraphError as ex:
                res = {"status": "failed", "error": str(ex)[:300], "code": ex.code,
                       "attempts": int((prev or {}).get("attempts", 0)) + 1,
                       "retry": not (ex.is_permission or ex.is_token)}
            except Exception as ex:  # noqa: BLE001
                res = {"status": "failed", "error": str(ex)[:300],
                       "attempts": int((prev or {}).get("attempts", 0)) + 1, "retry": False}
            reg.record(tag, platform, res); results.append((tag, platform, res))
    return results
