"""Cross-post guides-repo Reels to Facebook Page + Threads. Guides is read-only.

Source of truth (verified 2026-12-23): guides publish.yml creates a GitHub
Release (tag reel-YYYY-MM-DD-<slug>, asset reel.mp4, notes = exact caption)
-> Zapier -> Instagram, archives archive/<tag>.mp4 + <tag>-cover.jpg in-repo,
and writes state/posted/<lesson_id>.json {tag, posted, archive, title, hook}.
Keyword registry: guides state/lead_magnets.json. So this watcher needs no
guides change: it reads public archive/state/release data, dedupes by tag,
and publishes the same MP4 to FB Page (video_reels) and Threads (container).
Dry-run unless CROSSPOST_ENABLED=true and platform secrets are present.
"""
from __future__ import annotations
import json, os, re, time, urllib.request, urllib.parse
from pathlib import Path

GUIDES_RAW = "https://raw.githubusercontent.com/dataaimentor/guides/main"
GUIDES_API = "https://api.github.com/repos/dataaimentor/guides"
KEYWORD_LINE = re.compile(r"^📘 Comment ([A-Z0-9]+) and I'll DM you.*\n?", re.M)
from content_platform.promo import GUMROAD_LINE, FOLLOW_ALL_THREE, PINNED_COMMENT_TEXT, PIN_COMMENT_API

def _get(url, token=None):
    req = urllib.request.Request(url, headers={"User-Agent": "dataaimentor-crosspost",
        **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

from content_platform.crosspost.graph import GraphError, request as _graph_request


def _post(url, data, headers=None):
    return _graph_request("POST", url, data, headers=headers, timeout=60)

def latest_posted(limit=4):
    """Newest guides posted entries via public GitHub API (state/posted)."""
    files = _get(f"{GUIDES_API}/contents/state/posted")
    items = []
    for f in files:
        if f["name"].endswith(".json"):
            try: items.append(_get(f["download_url"]))
            except Exception: pass
    items = [i for i in items if i.get("tag") and i.get("archive")]
    return sorted(items, key=lambda i: i.get("posted", ""), reverse=True)[:limit]

def release_caption(tag):
    """Exact caption = release notes; None if release not visible yet."""
    try: return _get(f"{GUIDES_API}/releases/tags/{tag}").get("body") or None
    except Exception: return None

def adapt_caption(caption, keyword, platform):
    """Keyword first line, Gumroad + follow-all-three footer on every post.

    Never link the PDF directly (follow-gate bypass). Facebook DM exists
    (Messenger private reply); Threads has no DM API, so its CTA drives the
    keyword comment to Instagram/Facebook. Threads 500-char cap: CTA and
    footer are kept whole, the body is truncated to fit.
    """
    body = KEYWORD_LINE.sub("", caption or "").strip()
    # Dedupe promo lines if the source caption already carries them.
    body = "\n".join(l for l in body.splitlines()
                     if "dataaimentor.gumroad.com" not in l
                     and "on Instagram, Facebook and Threads" not in l).strip()
    if keyword and platform == "facebook":
        cta = f"📘 Comment {keyword} and I'll DM you the free PDF"
    elif keyword:
        cta = (f"📘 Free PDF: comment {keyword} on Instagram or Facebook "
               f"@dataaimentor and I'll DM it to you.")
    else:
        cta = "Follow @dataaimentor for daily Data + AI lessons."
    footer = f"{FOLLOW_ALL_THREE}\n{GUMROAD_LINE}"
    if platform == "threads":
        budget = 500 - len(cta) - len(footer) - 4  # two blank-line joins
        if len(body) > budget:
            body = body[:max(budget - 1, 0)].rstrip() + "…" if budget > 1 else ""
        parts = [cta] + ([body] if body else []) + [footer]
        return "\n\n".join(parts)[:500]
    # Facebook: footer before the hashtag line when one is present.
    lines = body.splitlines()
    tag_at = next((i for i, l in enumerate(lines)
                   if l.strip().startswith("#")), None)
    if tag_at is None:
        text = f"{cta}\n\n{body}\n\n{footer}" if body else f"{cta}\n\n{footer}"
    else:
        head = "\n".join(lines[:tag_at]).strip()
        tags = "\n".join(lines[tag_at:]).strip()
        text = f"{cta}\n\n{head}\n\n{footer}\n\n{tags}"
    return text

def post_pinned_gumroad_comment(platform, post_id, token, user_id=None,
                                version="v27.0"):
    """Post the Gumroad comment/reply; pinning itself has no official API.

    Returns pin_status="manual_required" honestly instead of pretending the
    comment is pinned. Facebook: comment as Page on the Reel.
    Threads: reply container to own post. Instagram: comment on media
    (for content-platform posts; guides IG posts are not touched here).
    """
    info = PIN_COMMENT_API[platform]
    if platform == "facebook":
        out = _post(f"https://graph.facebook.com/{version}/{post_id}/comments",
                    {"message": PINNED_COMMENT_TEXT, "access_token": token})
        cid = out.get("id")
    elif platform == "threads":
        base = "https://graph.threads.net/v1.0"
        c = _post(f"{base}/{user_id}/threads",
                  {"media_type": "TEXT", "text": PINNED_COMMENT_TEXT,
                   "reply_to_id": post_id, "access_token": token})
        out = _post(f"{base}/{user_id}/threads_publish",
                    {"creation_id": c["id"], "access_token": token})
        cid = out.get("id")
    elif platform == "instagram":
        out = _post(f"https://graph.facebook.com/{version}/{post_id}/comments",
                    {"message": PINNED_COMMENT_TEXT, "access_token": token})
        cid = out.get("id")
    else:
        raise ValueError(platform)
    return {"comment_id": cid, "pin_status": "manual_required",
            "can_pin_via_api": info["can_pin_via_api"], "note": info["note"]}

class Registry:
    """Dedupe: one entry per (tag, platform); claim before publish so a
    crashed/parallel run cannot double-post. Failed claims stay visible."""
    def __init__(self, path): self.path = Path(path)
    def load(self):
        return json.loads(self.path.read_text()) if self.path.exists() else {}
    def claim(self, tag, platform):
        reg = self.load(); key = f"{tag}:{platform}"
        if key in reg: return False
        reg[key] = {"status": "claimed", "at": int(time.time())}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(reg, indent=2)); return True
    def record(self, tag, platform, result):
        reg = self.load(); reg[f"{tag}:{platform}"] = result
        self.path.write_text(json.dumps(reg, indent=2))

def publish_facebook(mp4_url, caption, page_id, token, version="v27.0"):
    """Page Reels: start -> rupload (file_url header) -> finish. 30/day/Page."""
    start = _post(f"https://graph.facebook.com/{version}/{page_id}/video_reels",
                  {"upload_phase": "start", "access_token": token})
    vid, upload_url = start["video_id"], start["upload_url"]
    _graph_request("POST", upload_url, body=b"", timeout=180, headers={
        "Authorization": f"OAuth {token}", "file_url": mp4_url})
    _post(f"https://graph.facebook.com/{version}/{page_id}/video_reels",
          {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
           "description": caption, "access_token": token})
    return {"status": "published", "id": vid,
            "url": f"https://www.facebook.com/reel/{vid}"}

def publish_threads(mp4_url, caption, user_id, token):
    """Threads: VIDEO container (public video_url) -> poll FINISHED -> publish.
    500-char text, 250 API posts/24h. Token: threads_basic+threads_content_publish."""
    base = "https://graph.threads.net/v1.0"
    c = _post(f"{base}/{user_id}/threads",
              {"media_type": "VIDEO", "video_url": mp4_url,
               "text": caption, "access_token": token})
    cid = c["id"]
    for _ in range(30):
        st = _get(f"{base}/{cid}?fields=status,error_message&access_token={token}")
        if st.get("status") == "FINISHED": break
        if st.get("status") in ("ERROR", "EXPIRED"): raise RuntimeError(st)
        time.sleep(10)
    out = _post(f"{base}/{user_id}/threads_publish",
                {"creation_id": cid, "access_token": token})
    return {"status": "published", "id": out["id"]}

def _retryable(prev) -> bool:
    """Retry a failed upload (network, Meta processing) up to 3 times; never a
    permission or token failure, and never one that may have published."""
    return (prev.get("status") == "failed" and prev.get("retry") is True
            and int(prev.get("attempts", 1)) < 3)


def run(registry_path="data/crosspost/registry.json", dry_run=True, limit=2):
    reg, results = Registry(registry_path), []
    for item in latest_posted(limit):
        tag = item["tag"]
        caption = release_caption(tag) or item.get("caption_preview", "")
        m = KEYWORD_LINE.search(caption or "")
        keyword = m.group(1) if m else (item.get("lead_magnet") or {}).get("keyword")
        mp4 = f"{GUIDES_RAW}/{item['archive']}"
        for platform, fn, env in (
            ("facebook", publish_facebook, ("FB_PAGE_ID", "FB_PAGE_ACCESS_TOKEN")),
            ("threads", publish_threads, ("THREADS_USER_ID", "THREADS_ACCESS_TOKEN"))):
            prev = reg.load().get(f"{tag}:{platform}")
            if prev and not _retryable(prev):
                results.append((tag, platform, "already-done")); continue
            text = adapt_caption(caption, keyword, platform)
            if dry_run or not all(os.getenv(e) for e in env):
                results.append((tag, platform, f"dry-run/no-secrets: {text[:80]}…")); continue
            if not prev and not reg.claim(tag, platform):
                results.append((tag, platform, "claimed-elsewhere")); continue
            try:
                res = fn(mp4, text, os.getenv(env[0]), os.getenv(env[1]))
                res.update({"tag": tag, "keyword": keyword,
                            "pdf_url": (f"https://dataaimentor.github.io/guides/"
                                        f"reel-{keyword.lower()}.pdf"
                                        if keyword else None)})
                try:  # Gumroad first comment; pin is manual (no API)
                    res["pinned_comment"] = post_pinned_gumroad_comment(
                        platform, res["id"], os.getenv(env[1]),
                        user_id=os.getenv(env[0]))
                except Exception as e:
                    res["pinned_comment"] = {"status": "failed",
                                             "error": str(e)[:200],
                                             "pin_status": "manual_required"}
            except GraphError as e:
                res = {"status": "failed", "error": str(e)[:300], "code": e.code,
                       "attempts": int((prev or {}).get("attempts", 0)) + 1,
                       "retry": not (e.is_permission or e.is_token)}
            except Exception as e:  # unknown: keep claim, no silent duplicate
                res = {"status": "failed", "error": str(e)[:300],
                       "attempts": int((prev or {}).get("attempts", 0)) + 1, "retry": False}
            reg.record(tag, platform, res); results.append((tag, platform, res))
    return results
