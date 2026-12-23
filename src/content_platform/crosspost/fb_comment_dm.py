"""Facebook Page comment-keyword -> Messenger DM, follow-gated. Dry-run default.

Flow (mirrors Instagram gate, adapted to Meta Page rules):
1. Poller (15-min cron) or Page `feed` webhook finds keyword comments on
   cross-posted Reels (video ids from data/crosspost/registry.json).
2. ONE private reply per comment, within 7 days, can_reply_privately=true:
   POST /{page-id}/messages recipient={comment_id} "Send me the access"
   button, NO PDF link. Needs pages_messaging + MESSAGING task Page token.
3. User tap/reply opens 24h window. Follow check: Graph API has NO reliable
   per-user Page-follow lookup with a Page token (only aggregate
   followers_count; /{user}/likes needs that user's token+user_likes).
   So gate = ask to follow Page + tap "I'm following ✅", loop once,
   then deliver (same ask-once fallback as IG when status is hidden).
4. PDF link sent in-window only after that tap. Dedupe by comment_id in
   data/crosspost/fb_dm_state.json; never re-send a private reply.
Permissions: pages_show_list, pages_read_engagement, pages_manage_posts,
pages_messaging, pages_manage_metadata (webhook), pages_read_user_content.
Advanced Access/App Review needed to message non-app-role users.
Threads: NO DM/private-reply API exists - keyword replies there only get a
public reply pointing to Instagram/Facebook. Do not promise Threads DMs.
"""
from __future__ import annotations
import json, os, urllib.request, urllib.parse
from pathlib import Path

def _req(method, url, data=None):
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")

def keyword_comments(page_id, video_id, token, version="v27.0"):
    url = (f"https://graph.facebook.com/{version}/{video_id}/comments"
           f"?fields=id,message,from,created_time,can_reply_privately"
           f"&access_token={token}")
    return _req("GET", url).get("data", [])

def private_reply(page_id, comment_id, text, token, version="v27.0"):
    return _req("POST", f"https://graph.facebook.com/{version}/{page_id}/messages",
                {"recipient": json.dumps({"comment_id": comment_id}),
                 "message": json.dumps({"text": text}), "access_token": token})

def send_pdf(page_id, psid, pdf_url, token, version="v27.0"):
    """Only inside the 24h window opened by the user's tap/reply."""
    return _req("POST", f"https://graph.facebook.com/{version}/{page_id}/messages",
                {"recipient": json.dumps({"id": psid}),
                 "message": json.dumps({"text": f"Here's your free PDF 📘 {pdf_url}"}),
                 "access_token": token})

def run(state_path="data/crosspost/fb_dm_state.json", dry_run=True):
    page, token = os.getenv("FB_PAGE_ID"), os.getenv("FB_PAGE_ACCESS_TOKEN")
    if dry_run or not (page and token):
        return ["dry-run/no-secrets: FB comment-DM poller idle"]
    state = json.loads(Path(state_path).read_text()) if Path(state_path).exists() else {}
    registry = json.loads(Path("data/crosspost/registry.json").read_text()) \
        if Path("data/crosspost/registry.json").exists() else {}
    out = []
    for key, rec in registry.items():
        if not key.endswith(":facebook") or rec.get("status") != "published":
            continue
        for c in keyword_comments(page, rec["id"], token):
            cid = c["id"]
            if cid in state or not c.get("can_reply_privately"):
                continue
            state[cid] = {"status": "private-reply-claimed"}  # claim first
            Path(state_path).parent.mkdir(parents=True, exist_ok=True)
            Path(state_path).write_text(json.dumps(state, indent=2))
            try:
                private_reply(page, cid,
                    "Tap below and I'll send your free PDF 📘 "
                    "First follow this Page, then reply: I'm following ✅", token)
                state[cid] = {"status": "awaiting-follow-tap"}
            except Exception as e:
                state[cid] = {"status": "failed", "error": str(e)[:200]}
            Path(state_path).write_text(json.dumps(state, indent=2))
            out.append((cid, state[cid]["status"]))
    return out
