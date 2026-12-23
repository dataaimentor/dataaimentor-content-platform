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

def _get(url, token=None):
    req = urllib.request.Request(url, headers={"User-Agent": "dataaimentor-crosspost",
        **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

def _post(url, data, headers=None):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, headers=headers or {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"{}")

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
    """Keyword-DM is Instagram-only: never promise a DM here, never link the
    PDF directly (that bypasses the follow-gate). Drive to Instagram instead."""
    body = KEYWORD_LINE.sub("", caption or "").strip()
    if keyword and platform == "facebook":  # FB private-reply DM exists
        cta = f"📘 Comment {keyword} and I'll DM you the free PDF"
    elif keyword:  # Threads: no DM API, drive to IG/FB keyword comment
        cta = (f"📘 Free PDF: comment {keyword} on this Reel on Instagram "
               f"or Facebook @dataaimentor and I'll DM it to you.")
    else:
        cta = "Follow @dataaimentor for daily Data + AI lessons."
    text = f"{cta}\n\n{body}" if body else cta
    if platform == "threads" and len(text) > 500:  # Threads hard cap
        text = text[:497].rstrip() + "…"
    return text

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
    req = urllib.request.Request(upload_url, data=b"", method="POST", headers={
        "Authorization": f"OAuth {token}", "file_url": mp4_url})
    with urllib.request.urlopen(req, timeout=120) as r: r.read()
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
            if f"{tag}:{platform}" in reg.load():
                results.append((tag, platform, "already-done")); continue
            text = adapt_caption(caption, keyword, platform)
            if dry_run or not all(os.getenv(e) for e in env):
                results.append((tag, platform, f"dry-run/no-secrets: {text[:80]}…")); continue
            if not reg.claim(tag, platform):
                results.append((tag, platform, "claimed-elsewhere")); continue
            try:
                res = fn(mp4, text, os.getenv(env[0]), os.getenv(env[1]))
            except Exception as e:  # keep claim: no silent retry/duplicate
                res = {"status": "failed", "error": str(e)[:300]}
            reg.record(tag, platform, res); results.append((tag, platform, res))
    return results
