"""Facebook Page comment-keyword -> Messenger PDF, follow-gated. Dry-run default.

Flow (user, 23 Dec 2026: PDF via Messenger, ask follow on all three):
1. Poller (15-min) or Page `feed` webhook finds keyword comments on
   cross-posted guides Reels (registry records keyword + pdf_url per Reel).
2. ONE private reply per comment, within 7 days, can_reply_privately=true:
   POST /{page-id}/messages recipient={comment_id}, NO PDF link. Text asks
   to follow @dataaimentor on Instagram, Facebook and Threads, then reply
   "I'm following ✅". Needs pages_messaging + MESSAGING-task Page token.
3. User reply/tap opens the 24h Messenger window. Graph API has NO reliable
   per-user Page-follow lookup with a Page token (only aggregate
   followers_count), so the gate is the follow ask + tap, looped once:
   a non-confirming reply re-asks once, then delivers (ask-once fallback,
   same as Instagram when follow status is hidden) so nobody is stranded.
4. PDF + Gumroad line sent in-window only after the tap/fallback.
Dedupe by comment_id in data/crosspost/fb_dm_state.json; a private reply is
never re-sent. Permissions: pages_show_list, pages_read_engagement,
pages_manage_posts, pages_messaging, pages_manage_metadata (webhook),
pages_read_user_content. Advanced Access/App Review to message non-role users.
Threads: NO DM/private-reply API - never promise Threads DMs.
"""
from __future__ import annotations
import json, os, re, urllib.request, urllib.parse
from pathlib import Path
from content_platform.promo import GUMROAD_LINE, FOLLOW_ALL_THREE

PRIVATE_REPLY_TEXT = (
    "Hey! I'll send your free PDF here 📘\n"
    "First follow @dataaimentor on Instagram, Facebook and Threads for "
    "regular Data + AI updates, then reply: I'm following ✅")
REASK_TEXT = (
    "Almost there! Follow @dataaimentor on Instagram, Facebook and "
    "Threads, then reply: I'm following ✅ and I'll send the PDF.")
FOLLOWING_RE = re.compile(r"i'?m following|following ✅|done|followed", re.I)

def pdf_message(pdf_url):
    return (f"Here's your free PDF 📘 {pdf_url}\n\n{FOLLOW_ALL_THREE}\n"
            f"{GUMROAD_LINE}")

def advance(entry, inbound_text):
    """Pure gate state machine. Returns (new_status, reply_text_or_None).

    awaiting-follow-tap + confirming reply -> deliver.
    awaiting + other reply -> re-ask once (awaiting-reask).
    awaiting-reask + any reply -> deliver (ask-once fallback).
    delivered/failed -> ignore.
    """
    status = entry.get("status")
    if status == "awaiting-follow-tap":
        if FOLLOWING_RE.search(inbound_text or ""):
            return "delivered", pdf_message(entry["pdf_url"])
        return "awaiting-reask", REASK_TEXT
    if status == "awaiting-reask":
        return "delivered", pdf_message(entry["pdf_url"])
    return status, None

from content_platform.crosspost.graph import GraphError, request as _graph_request


def _req(method, url, data=None):
    return _graph_request(method, url, data, timeout=30)

def keyword_comments(video_id, token, version="v27.0"):
    """Comments on one reel. The `from` field needs pages_read_user_content;
    without it Graph answers 403, so retry without it (private replies go
    by comment id and do not need the commenter's id)."""
    base = f"https://graph.facebook.com/{version}/{video_id}/comments"
    try:
        return _req("GET", f"{base}?fields=id,message,from,created_time,can_reply_privately"
                           f"&access_token={token}").get("data", [])
    except GraphError as e:
        if not e.is_permission:
            raise
        return _req("GET", f"{base}?fields=id,message,created_time,can_reply_privately"
                           f"&access_token={token}").get("data", [])

def _send(page_id, recipient, text, token, version="v27.0"):
    return _req("POST", f"https://graph.facebook.com/{version}/{page_id}/messages",
                {"recipient": json.dumps(recipient),
                 "message": json.dumps({"text": text}), "access_token": token})

def private_reply(page_id, comment_id, token, version="v27.0"):
    """Step 2: one private reply, no PDF link."""
    return _send(page_id, {"comment_id": comment_id}, PRIVATE_REPLY_TEXT,
                 token, version)

def send_in_window(page_id, psid, text, token, version="v27.0"):
    """Steps 3-4: only inside the 24h window the user's reply opened."""
    return _send(page_id, {"id": psid}, text, token, version)

def recent_inbound(page_id, token, version="v27.0"):
    """Latest inbound Messenger texts: [(psid, text)] from Page conversations."""
    url = (f"https://graph.facebook.com/{version}/{page_id}/conversations"
           f"?fields=participants,messages.limit(5){{message,from,created_time}}"
           f"&access_token={token}")
    out = []
    for conv in _req("GET", url).get("data", []):
        for m in (conv.get("messages") or {}).get("data", []):
            frm = (m.get("from") or {}).get("id")
            if frm and frm != page_id and m.get("message"):
                out.append((frm, m["message"]))
                break  # newest inbound per conversation only
    return out

def _save(state_path, state):
    Path(state_path).parent.mkdir(parents=True, exist_ok=True)
    Path(state_path).write_text(json.dumps(state, indent=2))

def run(state_path="data/crosspost/fb_dm_state.json",
        registry_path="data/crosspost/registry.json", dry_run=True):
    page, token = os.getenv("FB_PAGE_ID"), os.getenv("FB_PAGE_ACCESS_TOKEN")
    if dry_run or not (page and token):
        return ["dry-run/no-secrets: FB comment-DM poller idle"]
    state = json.loads(Path(state_path).read_text()) if Path(state_path).exists() else {}
    registry = json.loads(Path(registry_path).read_text()) \
        if Path(registry_path).exists() else {}
    out = []
    # Step 1-2: keyword comments -> private reply (claim before send).
    for key, rec in registry.items():
        if not key.endswith(":facebook") or rec.get("status") != "published":
            continue
        keyword = (rec.get("keyword") or "").upper()
        if not keyword:
            continue
        try:
            comments = keyword_comments(rec["id"], token)
        except GraphError as e:  # one reel failing must not stop the others
            out.append((rec["id"], f"comments-unreadable: {e}"))
            continue
        for c in comments:
            cid = c["id"]
            if cid in state or not c.get("can_reply_privately"):
                continue
            if (c.get("from") or {}).get("id") == page:
                continue  # never private-reply to the Page's own comment
            if not re.search(rf"\b{re.escape(keyword)}\b",
                             (c.get("message") or "").upper()):
                continue
            state[cid] = {"status": "private-reply-claimed",
                          "keyword": keyword, "pdf_url": rec.get("pdf_url"),
                          "psid": (c.get("from") or {}).get("id")}
            _save(state_path, state)
            try:
                private_reply(page, cid, token)
                state[cid]["status"] = "awaiting-follow-tap"
            except Exception as e:
                state[cid] = {**state[cid], "status": "failed",
                              "error": str(e)[:200]}
            _save(state_path, state)
            out.append((cid, state[cid]["status"]))
    # Steps 3-4: inbound replies advance the gate; PDF only after tap.
    by_psid = {e["psid"]: cid for cid, e in state.items()
               if e.get("psid") and e.get("status", "").startswith("awaiting")}
    try:
        inbound = recent_inbound(page, token)
    except GraphError as e:
        out.append(("inbox", f"conversations-unreadable: {e}"))
        inbound = []
    for psid, text in inbound:
        cid = by_psid.get(psid)
        if not cid:
            continue
        entry = state[cid]
        if entry.get("last_inbound") == text:
            continue  # same message seen last poll; do not re-advance
        new_status, reply = advance(entry, text)
        entry["last_inbound"] = text
        if reply:
            try:
                send_in_window(page, psid, reply, token)
                entry["status"] = new_status
            except Exception as e:
                entry["status"] = "failed"; entry["error"] = str(e)[:200]
        _save(state_path, state)
        out.append((cid, entry["status"]))
    return out
