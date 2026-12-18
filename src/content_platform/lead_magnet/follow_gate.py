"""Follow-gated comment-to-DM (ManyChat-style), within Meta's messaging rules.

Flow (FOLLOW_GATE=true, the default):

1. Keyword comment -> ONE private reply (no PDF link yet) with a quick reply
   "Send me the access". Meta allows exactly one private reply per comment,
   within 7 days of the comment; follow-ups only after the recipient responds.
2. The user taps the quick reply. The tap arrives as a normal inbound message,
   which (a) opens the 24-hour standard messaging window and (b) grants the
   messaging consent the User Profile API needs before it will return
   ``is_user_follow_business``. A comment alone grants neither, so the follow
   check can only happen after this tap.
3. Following -> deliver the PDF link. Not following -> "Hey! It seems you're
   not following me yet..." with Visit Profile / I'm following quick replies;
   every "I'm following" tap re-checks, looping until they follow. Each tap
   restarts the 24-hour window, so every follow-up we send is inside it.
4. If the profile field is unavailable (permission/app-review gap, API error,
   field missing): still ask for the follow once, then deliver on the
   "I'm following" tap and log ``fallback_used`` -- never strand the user.

Quick-reply titles are capped at 20 characters by Meta; payloads carry the
comment id so webhook events map back to the exact pending offer even when a
user has several. Conversation polling (no hosted webhook) matches on the
recipient id returned by the private reply plus the tapped title text, since
message-detail reads do not expose quick-reply payloads.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any

PROFILE_URL = "https://www.instagram.com/dataaimentor/"
HANDLE = "@dataaimentor"

ACCESS_TITLE = "Send me the access"      # 18 chars, under Meta's 20-char cap
VISIT_TITLE = "Visit Profile"
FOLLOWING_TITLE = "I'm following ✅"

PAYLOAD_PREFIX = "FOLLOW_GATE"
ACTION_ACCESS = "ACCESS"
ACTION_VISIT = "VISIT"
ACTION_FOLLOWING = "FOLLOWING"

# State machine statuses stored per comment id in private_replies.json.
PENDING_ACCESS = "pending_access"    # private reply sent, awaiting the access tap
AWAITING_FOLLOW = "awaiting_follow"  # follow prompt sent, awaiting follow + tap
DELIVERED = "delivered"              # PDF link sent (terminal)
WINDOW_MISSED = "window_missed"      # tap seen >24h late; cannot legally follow up
GATE_STATUSES = (PENDING_ACCESS, AWAITING_FOLLOW)


def follow_gate_enabled(env: dict[str, str] | None = None) -> bool:
    """FOLLOW_GATE env flag; default true. FOLLOW_GATE=false restores direct PDF."""
    raw = (env if env is not None else os.environ).get("FOLLOW_GATE", "true")
    return str(raw).strip().lower() not in ("false", "0", "no", "off", "")


def payload(action: str, comment_id: str) -> str:
    return f"{PAYLOAD_PREFIX}:{action}:{comment_id}"


def parse_payload(raw: str | None) -> tuple[str, str] | None:
    """'FOLLOW_GATE:ACCESS:<comment_id>' -> (action, comment_id), else None."""
    parts = str(raw or "").split(":", 2)
    if len(parts) == 3 and parts[0] == PAYLOAD_PREFIX and parts[1] in (
        ACTION_ACCESS, ACTION_VISIT, ACTION_FOLLOWING,
    ) and parts[2]:
        return parts[1], parts[2]
    return None


def quick_reply(title: str, action: str, comment_id: str) -> dict[str, str]:
    return {"content_type": "text", "title": title[:20], "payload": payload(action, comment_id)}


def access_prompt(offer: dict[str, Any], comment_id: str) -> tuple[str, list[dict[str, str]]]:
    """The one private reply: thanks + tap-to-unlock, deliberately no PDF link."""
    pages = int(offer.get("pages") or 0)
    page_part = f"{pages}-page " if pages else ""
    text = (
        "Hey! Thanks so much for stopping by 😊\n\n"
        f"Your free {page_part}{offer['title']} PDF is ready.\n"
        "Tap below and I'll send you access shortly ✨"
    )
    return text, [quick_reply(ACCESS_TITLE, ACTION_ACCESS, comment_id)]


def follow_prompt(comment_id: str) -> tuple[str, list[dict[str, str]]]:
    text = (
        "Hey! It seems you're not following me yet\n"
        f"Would love it if you could check out my profile and hit follow 😊\n"
        f"{PROFILE_URL}\n\n"
        "Then tap below and I'll send your PDF straight away."
    )
    return text, [
        quick_reply(VISIT_TITLE, ACTION_VISIT, comment_id),
        quick_reply(FOLLOWING_TITLE, ACTION_FOLLOWING, comment_id),
    ]


def visit_profile_message(comment_id: str) -> tuple[str, list[dict[str, str]]]:
    """Answer to the Visit Profile tap (a quick reply cannot open the profile)."""
    text = (
        f"Here's my profile 👉 {PROFILE_URL}\n"
        f"Hit follow on {HANDLE}, come back here and tap below 👇"
    )
    return text, [quick_reply(FOLLOWING_TITLE, ACTION_FOLLOWING, comment_id)]


def delivery_text(offer: dict[str, Any]) -> str:
    pages = int(offer.get("pages") or 0)
    page_part = f"{pages}-page " if pages else ""
    return (
        "Hey there!\n"
        "Thanks for commenting 🙌 Here's the link I mentioned ⬇️\n\n"
        f"📘 Free {page_part}{offer['title']} PDF\n"
        f"{offer['url']}\n\n"
        f"Save it for later, and follow {HANDLE} for a new Data & AI lesson every day."
    )


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z ]", "", str(text or "").lower()).strip()


_TITLE_ACTIONS = {
    _normalise(ACCESS_TITLE): ACTION_ACCESS,
    _normalise(VISIT_TITLE): ACTION_VISIT,
    _normalise(FOLLOWING_TITLE): ACTION_FOLLOWING,
    "send access": ACTION_ACCESS,
    "im following": ACTION_FOLLOWING,
    "i am following": ACTION_FOLLOWING,
    "following": ACTION_FOLLOWING,
    "done": ACTION_FOLLOWING,
}


def action_from_text(text: str) -> str | None:
    """Map a tapped quick-reply title (polled message text) back to an action."""
    return _TITLE_ACTIONS.get(_normalise(text))


@dataclass(frozen=True)
class MessageEvent:
    """One inbound DM event: quick-reply tap, button postback, or plain text."""

    sender_id: str
    text: str = ""
    action: str | None = None        # FOLLOW_GATE action, when payload/title matches
    comment_id: str | None = None    # from the payload, when present
    message_id: str | None = None
    timestamp_ms: int | None = None


def extract_message_events(payload_body: dict[str, Any]) -> list[MessageEvent]:
    """Parse messaging webhook payloads (messages + messaging_postbacks fields).

    Handles both envelope shapes Meta uses: entry[].messaging[] (Facebook
    Login / Page) and entry[].changes[] with field=messages (Instagram Login).
    """
    events: list[MessageEvent] = []

    def add(sender_id: Any, text: str, raw_payload: Any, mid: Any, ts: Any) -> None:
        sender = str(sender_id or "").strip()
        if not sender:
            return
        parsed = parse_payload(str(raw_payload or ""))
        action, comment_id = parsed if parsed else (action_from_text(text), None)
        events.append(MessageEvent(
            sender_id=sender, text=text or "", action=action, comment_id=comment_id,
            message_id=str(mid) if mid else None,
            timestamp_ms=int(ts) if isinstance(ts, (int, float)) else None,
        ))

    for entry in payload_body.get("entry", []) or []:
        for item in entry.get("messaging", []) or []:
            sender = (item.get("sender") or {}).get("id")
            msg = item.get("message") or {}
            postback = item.get("postback") or {}
            if msg:
                add(sender, msg.get("text", ""), (msg.get("quick_reply") or {}).get("payload"),
                    msg.get("mid"), item.get("timestamp"))
            elif postback:
                add(sender, postback.get("title", ""), postback.get("payload"),
                    None, item.get("timestamp"))
        for change in entry.get("changes", []) or []:
            if change.get("field") not in ("messages", "messaging_postbacks"):
                continue
            val = change.get("value") or {}
            sender = (val.get("sender") or {}).get("id") or (val.get("from") or {}).get("id")
            msg = val.get("message") or {}
            postback = val.get("postback") or {}
            if msg:
                add(sender, msg.get("text", ""), (msg.get("quick_reply") or {}).get("payload"),
                    msg.get("mid") or msg.get("id"), val.get("timestamp"))
            elif postback:
                add(sender, postback.get("title", ""), postback.get("payload"),
                    None, val.get("timestamp"))
    return events
