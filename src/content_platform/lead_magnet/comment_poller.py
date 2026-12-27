"""Comment-keyword PDF delivery by polling, for accounts without a hosted webhook.

Every run (GitHub Actions, every 15 minutes):
1. list the account's recent posts and keep those whose caption says "Comment KEYWORD";
2. read each post's comments and keep those that contain the keyword (or GUIDE / PDF);
3. send each commenter one Instagram private reply. With FOLLOW_GATE=true
   (default) that reply carries no PDF link, only a "Send me the access"
   quick reply; the tap opens the 24-hour messaging window and the consent
   needed to check is_user_follow_business, and the PDF is delivered only
   after the follow check passes (see lead_magnet/follow_gate.py). Each run
   first polls conversations for taps from earlier runs, then new comments.
   FOLLOW_GATE=false restores the old direct-PDF private reply.

Which PDF a keyword resolves to (per-Reel keywords since 18 Dec 2026), in order:
1. the dynamic per-Reel registry (data/lead_magnet/registry.json, this repo);
2. the guides-repo URL pattern https://dataaimentor.github.io/guides/reel-<keyword>.pdf
   if a HEAD check says it exists (guides Reels register there, not here);
3. the generic catalog guide (config/lead_magnets.json) so old posts offering
   SQL / SPARK / ROADMAP etc. keep working.

Instagram rules this follows: a private reply goes to the author of one comment, only once per
comment, and only within 7 days of the comment. Comments by the account itself are skipped.
The state file keeps comment ids, outcomes and the app-scoped recipient id
returned by Meta (needed to match taps and send follow-ups), never usernames,
because this repo is public.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from content_platform.lead_magnet.catalog import Guide, LeadMagnetCatalog
from content_platform.lead_magnet.per_reel import (
    REGISTRY_PATH,
    dm_text as per_reel_dm_text,
    guides_pattern_url,
    registry_entry_for,
)
from content_platform.lead_magnet import follow_gate as fg
from content_platform.lead_magnet.meta_messaging_client import AUTH_ERROR_CODES, MetaMessagingClient, MetaMessagingError
from content_platform.utils.logging import redact_secrets

REPLY_WINDOW = timedelta(days=7)
MAX_ATTEMPTS = 3


def is_already_replied(exc: Exception) -> bool:
    """Meta: comment already has a private reply (e.g. another
    automation replied first). That is done, not a retryable failure
    (19 Dec record burned 3 attempts on exactly this)."""
    msg = str(exc).lower()
    return "already has a reply" in msg or "already replied" in msg
PERMISSION_CODES = AUTH_ERROR_CODES | {3, 230, 551, 10903}

GetJson = Callable[[str], dict[str, Any]]
UrlCheck = Callable[[str], bool]


class GraphReadError(RuntimeError):
    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(redact_secrets(message))
        self.code = code


def _parse_ts(value: str) -> datetime | None:
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z")
    except (TypeError, ValueError):
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None


def default_get_json(token: str) -> GetJson:
    def get(url: str) -> dict[str, Any]:
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                err = json.loads(raw).get("error", {})
            except json.JSONDecodeError:
                err = {"message": raw[:300]}
            raise GraphReadError(f"Graph read failed (HTTP {exc.code}, code={err.get('code')}): {err.get('message')}", err.get("code")) from exc
    return get


def default_url_check(url: str) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "dataaimentor-lead-magnet"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 400
    except Exception:  # noqa: BLE001 - any failure means "use the fallback link"
        return False


def _person_key(user_id) -> str:
    """A one-way key for "same person", so no commenter id is stored."""
    import hashlib
    uid = str(user_id or "")
    return hashlib.sha256(("dam|" + uid).encode()).hexdigest()[:16] if uid else ""


def any_word() -> bool:
    """27 Dec 2026 (owner): every comment on a reel that offers a PDF gets it,
    whatever the words. COMMENT_ANY_WORD=off goes back to the keyword only."""
    return os.environ.get("COMMENT_ANY_WORD", "on").strip().lower() not in ("off", "false", "0")


@dataclass
class PollResult:
    posts_with_offer: int = 0
    comments_seen: int = 0
    matched: int = 0
    sent: int = 0
    would_send: int = 0
    failed: int = 0
    skipped_expired: int = 0
    gate_sends: int = 0        # follow-gate follow-up DMs sent this run
    follow_prompts: int = 0    # "not following yet" prompts sent
    delivered: int = 0         # PDFs delivered after the follow gate
    window_missed: int = 0     # taps seen after the 24-hour window closed
    inbound_error: str = ""    # conversation polling failure, if any
    stopped_reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


class StateFile:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"version": "1.0", "comments": {}}
        self.changed = False

    def get(self, comment_id: str) -> dict[str, Any]:
        return self.data["comments"].get(comment_id, {})

    def records(self) -> dict[str, dict[str, Any]]:
        return self.data["comments"]

    def put(self, comment_id: str, **fields: Any) -> None:
        rec = {**self.get(comment_id), **fields, "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        self.data["comments"][comment_id] = rec
        self.changed = True

    def save(self) -> None:
        if self.changed:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class CommentKeywordPoller:
    def __init__(
        self,
        catalog: LeadMagnetCatalog,
        state: StateFile,
        ig_user_id: str,
        get_json: GetJson,
        sender: MetaMessagingClient | None,
        graph_base: str = "https://graph.facebook.com/v27.0",
        url_check: UrlCheck = default_url_check,
        now: datetime | None = None,
        max_sends: int = 25,
        media_limit: int = 30,
        sleep_fn: Callable[[float], None] = time.sleep,
        log: Callable[[str], None] = print,
        registry_path: Path | None = None,
        follow_gate: bool | None = None,
        page_id: str = "",
        login_flow: str = "",
    ) -> None:
        self.catalog, self.state, self.ig_user_id = catalog, state, ig_user_id
        self.get_json, self.sender, self.graph_base = get_json, sender, graph_base.rstrip("/")
        self.url_check, self.now = url_check, now or datetime.now(timezone.utc)
        self.max_sends, self.media_limit, self.sleep_fn, self.log = max_sends, media_limit, sleep_fn, log
        self._url_cache: dict[str, str] = {}
        self.registry_path = Path(registry_path or REGISTRY_PATH)
        self._offer_cache: dict[str, dict[str, Any] | None] = {}
        self.follow_gate = fg.follow_gate_enabled() if follow_gate is None else follow_gate
        self.page_id, self.login_flow = page_id, login_flow

    def _get(self, path: str, **params: Any) -> dict[str, Any]:
        return self.get_json(f"{self.graph_base}/{path}?{urllib.parse.urlencode(params)}")

    def pdf_url(self, guide: Guide) -> str:
        if guide.id not in self._url_cache:
            urls = self.catalog.pdf_urls(guide)
            self._url_cache[guide.id] = next((u for u in urls if self.url_check(u)), urls[-1])
        return self._url_cache[guide.id]

    def resolve_offer(self, caption: str) -> dict[str, Any] | None:
        """The PDF a caption's keyword delivers: registry -> guides pattern -> catalog."""
        keyword = self.catalog.keyword_from_caption(caption)
        if not keyword:
            return None
        if keyword in self._offer_cache:
            return self._offer_cache[keyword]
        offer: dict[str, Any] | None = None
        entry = registry_entry_for(keyword, self.registry_path)
        if entry and entry.get("url"):
            offer = {"keyword": keyword, "id": f"reel-{keyword.lower()}",
                     "title": entry.get("title") or f"{keyword.title()} Guide",
                     "pages": entry.get("pages"), "url": entry["url"]}
        if offer is None:
            pattern_url = guides_pattern_url(keyword)
            if pattern_url and self.url_check(pattern_url):
                m = re.search(r"free (?:(\d+)-page )?(.+?) PDF", caption or "")
                offer = {"keyword": keyword, "id": f"reel-{keyword.lower()}",
                         "title": (m.group(2).strip() if m else f"{keyword.title()} Guide"),
                         "pages": int(m.group(1)) if m and m.group(1) else None,
                         "url": pattern_url}
        if offer is None:
            _kw, guide = self.catalog.for_caption(caption)
            if guide:
                offer = {"keyword": keyword, "id": guide.id, "title": guide.title,
                         "pages": 20, "url": self.pdf_url(guide), "guide": guide}
        self._offer_cache[keyword] = offer
        return offer

    def recent_posts(self) -> list[dict[str, Any]]:
        data = self._get(f"{self.ig_user_id}/media", fields="id,caption,timestamp,comments_count", limit=self.media_limit)
        oldest = self.now - REPLY_WINDOW - timedelta(days=1)
        return [m for m in data.get("data", []) if (_parse_ts(m.get("timestamp", "")) or self.now) >= oldest]

    def comments(self, media_id: str) -> list[dict[str, Any]]:
        out, url = [], None
        data = self._get(f"{media_id}/comments", fields="id,text,timestamp,from", limit=50)
        for _ in range(5):  # at most 250 comments per post per run
            out.extend(data.get("data", []))
            url = (data.get("paging") or {}).get("next")
            if not url:
                break
            data = self.get_json(url)
        return out


    def _already_offered(self, who: str, media_id: str, cid: str) -> bool:
        """Once per person per reel: a second comment from the same person on
        the same reel gets no second DM (owner, 27 Dec: any comment counts)."""
        for other_id, rec in self.state.records().items():
            if other_id != cid and rec.get("from_id") == who and rec.get("media_id") == media_id \
                    and rec.get("status") not in (None, "failed"):
                return True
        return False

    # ---- follow gate ----------------------------------------------------
    def _offer_from_record(self, rec: dict[str, Any]) -> dict[str, Any]:
        return {"keyword": rec.get("keyword"), "id": rec.get("guide"),
                "title": rec.get("title") or "Data & AI Guide",
                "pages": rec.get("pages"), "url": rec.get("pdf_url")}

    def _find_gate_comment(self, event: fg.MessageEvent) -> str | None:
        if event.comment_id and self.state.get(event.comment_id).get("status") in fg.GATE_STATUSES:
            return event.comment_id
        candidates = [cid for cid, rec in self.state.records().items()
                      if rec.get("status") in fg.GATE_STATUSES
                      and str(rec.get("recipient_id") or "") == event.sender_id]
        return candidates[0] if candidates else None

    def handle_message_event(self, event: fg.MessageEvent, send: bool = True) -> dict[str, Any]:
        """Advance one pending offer from an inbound tap/message.

        Used by conversation polling here and by the webhook handler
        (scripts/lead_magnet_webhook.py) when a hosted webhook exists.
        Follow-ups are sent only inside the 24-hour window the tap opened.
        """
        if not event.action or self.sender is None:
            return {"status": "ignored"}
        cid = self._find_gate_comment(event)
        if not cid:
            return {"status": "ignored", "reason": "no_pending_offer"}
        rec = self.state.get(cid)
        if rec.get("recipient_id") and str(rec["recipient_id"]) != event.sender_id:
            return {"status": "ignored", "reason": "sender_mismatch"}
        if event.message_id and event.message_id == rec.get("last_inbound_message_id"):
            return {"status": "ignored", "reason": "duplicate"}
        inbound_at = (datetime.fromtimestamp(event.timestamp_ms / 1000, tz=timezone.utc)
                      if event.timestamp_ms else self.now)
        recipient = str(rec.get("recipient_id") or event.sender_id)
        base = {"recipient_id": recipient, "last_inbound_message_id": event.message_id,
                "last_inbound_at": inbound_at.strftime("%Y-%m-%dT%H:%M:%SZ")}
        if self.now - inbound_at > timedelta(hours=24):
            # Meta: follow-ups only within 24h of the response. Do not send;
            # a fresh keyword comment starts a new private reply.
            self.state.put(cid, **base, status=fg.WINDOW_MISSED)
            self.log(f"follow-gate tap for comment {cid} seen after 24h window; not sending")
            return {"status": fg.WINDOW_MISSED, "comment_id": cid}
        if not send:
            return {"status": "would_handle", "comment_id": cid, "action": event.action}
        offer = self._offer_from_record(rec)
        try:
            if event.action == fg.ACTION_VISIT:
                text, quick = fg.visit_profile_message(cid)
                self.sender.send_message(recipient, text, quick_replies=quick)
                self.state.put(cid, **base, status=fg.AWAITING_FOLLOW)
                return {"status": fg.AWAITING_FOLLOW, "comment_id": cid, "sent": 1}
            checker = getattr(self.sender, "is_following", None)
            following = checker(recipient) if checker else None
            checks = int(rec.get("follow_checks", 0)) + 1
            if following is True or (following is None and rec.get("fallback_prompt_sent")):
                # Following, or profile field unavailable after we already
                # asked once: deliver, logging the fallback honestly.
                self.sender.send_message(recipient, fg.delivery_text(offer))
                self.state.put(cid, **base, status=fg.DELIVERED, follow_checks=checks,
                               follow_check="following" if following else "unavailable",
                               fallback_used=following is None,
                               delivered_at=self.now.strftime("%Y-%m-%dT%H:%M:%SZ"))
                return {"status": fg.DELIVERED, "comment_id": cid, "sent": 1,
                        "fallback_used": following is None}
            text, quick = fg.follow_prompt(cid)
            self.sender.send_message(recipient, text, quick_replies=quick)
            self.state.put(cid, **base, status=fg.AWAITING_FOLLOW, follow_checks=checks,
                           follow_check="not_following" if following is False else "unavailable",
                           fallback_prompt_sent=following is None or bool(rec.get("fallback_prompt_sent")))
            return {"status": fg.AWAITING_FOLLOW, "comment_id": cid, "sent": 1, "follow_prompt": 1}
        except MetaMessagingError as exc:
            self.log(f"follow-gate follow-up failed for comment {cid}: {exc}")
            self.state.put(cid, **base, gate_error=str(exc)[:300])
            return {"status": "failed", "comment_id": cid, "error": str(exc),
                    "error_code": exc.error_code}

    def _conversations(self) -> list[dict[str, Any]]:
        base_id = self.page_id if (self.page_id and self.login_flow in ("facebook_login", "unified_login")) else self.ig_user_id
        data = self._get(f"{base_id}/conversations", platform="instagram",
                         fields="participants,updated_time,messages{id,created_time,from,message}",
                         limit=25)
        return data.get("data", [])

    @staticmethod
    def _participant_ids(conv: dict[str, Any]) -> list[str]:
        parts = conv.get("participants") or {}
        rows = parts.get("data", []) if isinstance(parts, dict) else parts
        return [str(r.get("id")) for r in rows if r.get("id")]

    def process_inbound(self, res: PollResult) -> None:
        """Poll conversations for quick-reply taps on pending gate offers."""
        pending = {cid: rec for cid, rec in self.state.records().items()
                   if rec.get("status") in fg.GATE_STATUSES}
        if not pending or self.sender is None:
            return
        try:
            conversations = self._conversations()
        except GraphReadError as exc:
            # Loud, but do not block new private replies: taps simply wait
            # for a run where conversation reads work (permission fix).
            res.inbound_error = str(exc)[:300]
            self.log(f"conversation polling failed (follow-gate taps not processed): {exc}")
            return
        for cid, rec in list(pending.items()):
            if self.state.get(cid).get("status") not in fg.GATE_STATUSES:
                continue
            recipient = str(rec.get("recipient_id") or "")
            conv = next((c for c in conversations if recipient and recipient in self._participant_ids(c)), None)
            if conv is None and not recipient:
                # Private-reply response carried no recipient id: match the
                # thread containing our own gate prompt for this offer.
                title = str(rec.get("title") or "")
                for c in conversations:
                    msgs = ((c.get("messages") or {}).get("data") or [])
                    if title and any(title in str(m.get("message") or "") for m in msgs):
                        others = [pid for pid in self._participant_ids(c) if pid != self.ig_user_id]
                        if others:
                            conv, recipient = c, others[0]
                            self.state.put(cid, recipient_id=recipient)
                        break
            if conv is None:
                continue
            messages = sorted(((conv.get("messages") or {}).get("data") or []),
                              key=lambda m: str(m.get("created_time") or ""))
            for m in messages:
                if self.state.get(cid).get("status") not in fg.GATE_STATUSES:
                    break
                sender_id = str((m.get("from") or {}).get("id") or "")
                if sender_id != recipient:
                    continue
                action = fg.action_from_text(str(m.get("message") or ""))
                if not action:
                    continue
                ts = _parse_ts(m.get("created_time") or "")
                started = _parse_ts(rec.get("gate_started_at") or "")
                if ts and started and ts < started - timedelta(minutes=5):
                    continue
                if res.sent + res.gate_sends >= self.max_sends:
                    res.stopped_reason = f"reached {self.max_sends} replies this run; the rest go next run"
                    return
                out = self.handle_message_event(fg.MessageEvent(
                    sender_id=sender_id, text=str(m.get("message") or ""), action=action,
                    comment_id=cid, message_id=str(m.get("id")) if m.get("id") else None,
                    timestamp_ms=int(ts.timestamp() * 1000) if ts else None))
                res.gate_sends += int(out.get("sent", 0))
                res.follow_prompts += int(out.get("follow_prompt", 0))
                res.delivered += 1 if out.get("status") == fg.DELIVERED else 0
                res.window_missed += 1 if out.get("status") == fg.WINDOW_MISSED else 0
                if out.get("status") == "failed":
                    res.failed += 1
                    if out.get("error_code") in PERMISSION_CODES:
                        res.stopped_reason = (f"Instagram refused follow-up messages "
                                              f"(code {out.get('error_code')}); see run log")
                        return
                if out.get("sent"):
                    self.sleep_fn(1.0)

    def run(self, send: bool) -> PollResult:
        res = PollResult()
        if self.follow_gate and send and self.sender is not None:
            self.process_inbound(res)
            if res.stopped_reason:
                return res
        for post in self.recent_posts():
            offer = self.resolve_offer(post.get("caption") or "")
            if not offer:
                continue
            keyword = offer["keyword"]
            res.posts_with_offer += 1
            if not int(post.get("comments_count") or 0):
                continue
            words = self.catalog.keywords_for(keyword)
            for c in self.comments(post["id"]):
                res.comments_seen += 1
                cid = str(c.get("id", ""))
                if not cid or str((c.get("from") or {}).get("id", "")) == self.ig_user_id:
                    continue
                if not (any_word() or self.catalog.comment_asks(c.get("text", ""), words)):
                    continue
                res.matched += 1
                prev = self.state.get(cid)
                who = _person_key((c.get("from") or {}).get("id", ""))
                if who and self._already_offered(who, post["id"], cid):
                    continue
                if prev.get("status") in ("sent", "expired", "already_replied",
                                          fg.DELIVERED, fg.WINDOW_MISSED,
                                          fg.PENDING_ACCESS, fg.AWAITING_FOLLOW) \
                        or int(prev.get("attempts", 0)) >= MAX_ATTEMPTS:
                    continue
                ts = _parse_ts(c.get("timestamp", ""))
                if ts and self.now - ts > REPLY_WINDOW:
                    res.skipped_expired += 1
                    self.state.put(cid, media_id=post["id"], guide=offer["id"], status="expired")
                    continue
                if not send or self.sender is None:
                    res.would_send += 1
                    self.log(f"[dry-run] would send '{offer['title']}' for comment {cid} on media {post['id']}")
                    continue
                if res.sent + res.gate_sends >= self.max_sends:
                    res.stopped_reason = f"reached {self.max_sends} replies this run; the rest go next run"
                    return res
                try:
                    if self.follow_gate:
                        text, quick = fg.access_prompt(offer, cid)
                        out = self.sender.send_private_reply(cid, text, quick_replies=quick)
                        self.state.put(cid, media_id=post["id"], guide=offer["id"], from_id=who,
                                       status=fg.PENDING_ACCESS, keyword=keyword,
                                       title=offer["title"], pages=offer.get("pages"),
                                       pdf_url=offer["url"], recipient_id=out.get("recipient_id"),
                                       gate_started_at=self.now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                       attempts=int(prev.get("attempts", 0)) + 1,
                                       message_id=out.get("message_id"))
                    else:
                        dm = (self.catalog.dm_text(offer["guide"], offer["url"]) if offer.get("guide")
                              else per_reel_dm_text(offer))
                        out = self.sender.send_private_reply(cid, dm)
                        self.state.put(cid, media_id=post["id"], guide=offer["id"], from_id=who, status="sent",
                                       attempts=int(prev.get("attempts", 0)) + 1, message_id=out.get("message_id"))
                    res.sent += 1
                    self.sleep_fn(1.0)
                except MetaMessagingError as exc:
                    if is_already_replied(exc):
                        self.state.put(cid, media_id=post["id"], guide=offer["id"],
                                       status="already_replied",
                                       attempts=int(prev.get("attempts", 0)) + 1,
                                       error=str(exc)[:300])
                        self.log(f"comment {cid} already has a reply; marking done")
                        continue
                    res.failed += 1
                    self.state.put(cid, media_id=post["id"], guide=offer["id"], status="failed",
                                   attempts=int(prev.get("attempts", 0)) + 1, error=str(exc)[:300])
                    self.log(f"private reply failed for comment {cid}: {exc}")
                    if exc.error_code in PERMISSION_CODES:
                        # Missing permission or messaging switched off: stop instead of failing every comment.
                        self.state.put(cid, attempts=int(prev.get("attempts", 0)))  # don't use up its tries
                        res.stopped_reason = f"Instagram refused private replies (code {exc.error_code}); see run log"
                        return res
        return res


def build_from_env(state_path: Path, send: bool) -> CommentKeywordPoller:
    token = os.environ.get("META_ACCESS_TOKEN", "").strip()
    ig_user_id = os.environ.get("META_IG_USER_ID", "").strip()
    missing = [name for name, value in (("META_IG_USER_ID", ig_user_id), ("META_ACCESS_TOKEN", token)) if not value]
    if missing:
        # Fail loudly: a silent no-op here looks exactly like "DMs just don't arrive".
        raise SystemExit(
            "Comment-to-DM cannot run: missing environment variable(s): " + ", ".join(missing) +
            ". In GitHub Actions add them as repository secrets under "
            "Settings -> Secrets and variables -> Actions (see PUBLISHING.md section 5)."
        )
    flow = os.environ.get("META_LOGIN_FLOW", "unified_login").strip().lower()
    version = os.environ.get("META_API_VERSION", "v27.0").strip()
    host = "https://graph.instagram.com" if flow == "instagram_login" else "https://graph.facebook.com"
    sender = MetaMessagingClient(access_token=token, login_flow=flow, api_version=version, ig_user_id=ig_user_id) if send else None
    max_sends = int(os.environ.get("LEAD_MAGNET_MAX_SENDS", "25") or 25)
    return CommentKeywordPoller(
        catalog=LeadMagnetCatalog.load(),
        state=StateFile(state_path),
        ig_user_id=ig_user_id,
        get_json=default_get_json(token),
        sender=sender,
        graph_base=f"{host}/{version}",
        max_sends=max_sends,
        follow_gate=fg.follow_gate_enabled(),
        page_id=os.environ.get("META_PAGE_ID", "").strip(),
        login_flow=flow,
    )
