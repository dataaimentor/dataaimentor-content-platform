"""Public replies to comments on OUR OWN posts (25 Dec 2026).

Owner wants the PR side fully automatic. Instagram's API lets a business
account reply to comments on its own media (instagram_manage_comments). It
does not allow commenting on other people's posts or cold DMs, and doing
that with automation gets accounts restricted, so this module never does.

Rules (also in playbooks/distribution/RULEBOOK.md):
- only comments from the last 72 hours, never our own, each answered once;
- keyword comments get "check your DMs" (the PDF goes by the DM poller);
- questions get an honest pointer, everyone else a short thanks plus the
  next trap; replies rotate so no post shows the same sentence twice;
- no @names and no other account is ever tagged or mentioned (owner rule);
- spam, links and abuse get no reply; at most 15 replies a run, spaced out.
COMMUNITY_REPLIES=false stops sending.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from content_platform.crosspost.graph import GraphError, request

WINDOW = timedelta(days=7)  # 27 Dec 2026 (owner): "so that we don't lose any one"
MAX_REPLIES = 15
SPAM = re.compile(r"https?://|www\.|\bdm me\b|promot|followers? for|crypto|bitcoin|forex|"
                  r"giveaway|check my (page|profile)|collab\?|\bsex\b|onlyfans", re.I)
ABUSE = re.compile(r"\b(idiot|stupid|scam|fake|trash|f+u+c+k|bitch)\b", re.I)
KEYWORD = re.compile(r"\b([A-Z][A-Z0-9]{2,15})\b")

# 25 Dec 2026 owner rule: never tag or mention any other account. Replies
# carry no @names (a reply already notifies the commenter) and no "tag a
# friend" prompts; mention_free() strips any @handle that is not ours.
OWN_HANDLES = {"@dataaimentor", "@dataainews"}

THANKS = [
    "Thank you! Trap #{next} drops tomorrow at 8, follow so you don't miss it.",
    "Glad it helped. Save it for your next SQL interview.",
    "Appreciate it! Which data topic should I break down next?",
    "Thanks for watching. More traps every morning.",
    "Means a lot! A simple explainer goes up every evening too.",
    "Happy it clicked. Try it on your own table today.",
]
QUESTION = [
    "Good question! The full walkthrough is in the free PDF: comment the keyword and I'll DM it.",
    "Great question. I'll cover this in a reel soon; the PDF has the runnable example meanwhile.",
    "Good one. Short answer is in the PDF, comment the keyword and it's yours.",
]
DM_SENT = [
    "Sent! Check your DMs 📩",
    "On its way, check your message requests if you don't see it 📩",
    "Done! The PDF is in your DMs.",
    "Check your inbox, the PDF is there 📩",
]
EMOJI_ONLY = ["🙌 thank you!", "Thank you 🙏", "💜", "🙌"]


def mention_free(text: str) -> str:
    """Remove any @handle that is not one of ours."""
    return re.sub(r"\s*@[A-Za-z0-9_.]+",
                  lambda m: m.group(0) if m.group(0).strip().lower() in OWN_HANDLES else "", text).strip()


def _ts(v: str) -> datetime | None:
    try:
        return datetime.strptime(v.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S%z")
    except Exception:  # noqa: BLE001
        return None


def offers_pdf(caption: str) -> bool:
    from content_platform.lead_magnet.comment_poller import any_word
    return any_word() and bool(re.search(r"\b[Cc]omment\s+[A-Z][A-Z0-9]{1,14}\b", caption or ""))


def classify(text: str, keywords: set[str]) -> str | None:
    t = (text or "").strip()
    if not t or SPAM.search(t) or ABUSE.search(t):
        return None
    if any(k in keywords for k in KEYWORD.findall(t.upper())):
        return "dm"
    if not re.search(r"[A-Za-z0-9]", t):
        return "emoji"
    if "?" in t:
        return "question"
    return "thanks"


def compose(kind: str, name: str, used: set[str], next_trap: int, seq: int) -> str:
    pool = {"dm": DM_SENT, "emoji": EMOJI_ONLY, "question": QUESTION}.get(kind, THANKS)
    for i in range(len(pool)):
        text = mention_free(pool[(seq + i) % len(pool)].format(next=next_trap))
        if text not in used:
            used.add(text)
            return text
    return mention_free(pool[seq % len(pool)].format(next=next_trap))


class AutoReplier:
    def __init__(self, ig_user_id: str, token: str, state_path: Path, keywords: set[str],
                 graph: str = "https://graph.facebook.com/v27.0", next_trap: int = 2,
                 req: Callable[..., Any] = request, now: datetime | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        self.ig, self.token, self.graph = ig_user_id, token, graph
        self.state_path, self.keywords, self.next_trap = state_path, keywords, next_trap
        self.req, self.sleep = req, sleep
        self.now = now or datetime.now(timezone.utc)
        self.state: dict[str, Any] = (json.loads(state_path.read_text())
                                      if state_path.exists() else {})

    def _get(self, path: str, **params) -> dict:
        q = "&".join(f"{k}={v}" for k, v in params.items())
        return self.req("GET", f"{self.graph}/{path}?{q}&access_token={self.token}", timeout=30)

    def run(self, send: bool) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        sent = 0
        media = self._get(f"{self.ig}/media", fields="id,timestamp,caption", limit=25).get("data", [])
        for m in media:
            if (self.now - (_ts(m.get("timestamp", "")) or self.now)) > WINDOW:
                continue
            used = set(self.state.get(f"post:{m['id']}", []))
            try:
                comments = self._get(f"{m['id']}/comments",
                                     fields="id,text,timestamp,username,from", limit=50).get("data", [])
            except GraphError as e:
                out.append((m["id"], f"comments-unreadable: {e}")); continue
            for seq, c in enumerate(comments):
                cid = c["id"]
                who = (c.get("from") or {}).get("id") or ""
                if cid in self.state or who == self.ig:
                    continue
                if (self.now - (_ts(c.get("timestamp", "")) or self.now)) > WINDOW:
                    continue
                kind = classify(c.get("text", ""), self.keywords)
                if kind is not None and offers_pdf(m.get("caption", "")):
                    # Any comment on a PDF reel gets the PDF by DM (owner, 27 Dec),
                    # so the public reply points to the DMs.
                    kind = "dm"
                if kind is None:
                    self.state[cid] = {"status": "skipped"}; continue
                if sent >= MAX_REPLIES:
                    out.append(("run", f"reached {MAX_REPLIES} replies; rest next run")); break
                text = compose(kind, c.get("username") or (c.get("from") or {}).get("username", ""),
                               used, self.next_trap, seq + len(self.state))
                if send:
                    try:
                        self.req("POST", f"{self.graph}/{cid}/replies",
                                 {"message": text, "access_token": self.token}, timeout=30)
                        self.state[cid] = {"status": "replied", "kind": kind}
                        sent += 1
                        self.sleep(3)
                    except GraphError as e:
                        self.state[cid] = {"status": "failed", "error": str(e)[:200]}
                        if e.is_permission or e.is_token:
                            out.append(("run", f"stopped: {e}")); self._save(m["id"], used); return out
                else:
                    self.state[cid] = {"status": "would-reply", "kind": kind}
                out.append((cid, f"{kind}: {text}"))
            self._save(m["id"], used)
        return out

    def _save(self, media_id: str, used: set[str]) -> None:
        self.state[f"post:{media_id}"] = sorted(used)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=1))
