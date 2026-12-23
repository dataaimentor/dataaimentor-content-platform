"""Append-only agent channel: the shared room for the 20 core agents.

One JSON object per line (JSONL), append-only so history is never
rewritten: a claim, an assignment, or a resolution is a *new* message
that references the task/blocker it changes. Current state
(``open_tasks`` / ``open_blockers``) is derived by folding the log.

The management monitor is ``route_blockers``: unowned blockers get an
owner (mentioned agent first, else the department monitor), and only
critical blockers -- ``meta.severity == "critical"`` or open > 24h --
escalate to the CEO list. Everything else is handled inside the team.

Stdlib only, no paid services. Corrupt/partial lines are skipped on
read, never fatal. Appends are single-write + fsync under an advisory
file lock where available, so concurrent agents cannot interleave a
line.
"""
from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

try:  # POSIX advisory locking; absent on some platforms, appends still atomic-ish
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

DEFAULT_CHANNEL_PATH = Path("data/agent_channel/channel.jsonl")
MESSAGE_TYPES = {"message", "task", "blocker", "decision", "standup", "action", "strategy"}
CLOSED_STATUSES = {"done", "resolved", "closed", "cancelled", "canceled"}
MANAGEMENT_MONITOR = "management_monitor"
CEO = "ceo"

# Department -> monitor (manager). Mirrors agents/departments.py; the
# live registry is preferred when importable (see _department_maps).
FALLBACK_DEPARTMENT_MONITORS: dict[str, str] = {
    "research": "fact_check",
    "script": "fact_check",
    "design": "palette_agent",
    "editing": "palette_agent",
    "voice": "community_agent",
    "caption_pdf": "community_agent",
    "qa": "analytics_feedback",
    "ops": "analytics_feedback",
    "monitor": "analytics_feedback",
}
FALLBACK_AGENT_DEPARTMENTS: dict[str, str] = {
    "topic_scout": "research", "opportunity_scout": "research",
    "hook_agent": "script", "scriptwriter": "script",
    "visual_director": "design", "uniqueness_agent": "design",
    "storyboard_agent": "editing", "motion_agent": "editing",
    "voice_agent": "voice", "typography_agent": "voice",
    "caption_cta": "caption_pdf", "pdf_agent": "caption_pdf",
    "qa_critic": "qa", "frame_qa_critic": "qa",
    "publisher_agent": "ops", "archivist_agent": "ops",
    "fact_check": "monitor", "palette_agent": "monitor",
    "community_agent": "monitor", "analytics_feedback": "monitor",
}
MONITOR_AGENTS = ("fact_check", "palette_agent", "community_agent",
                  "analytics_feedback")
_MENTION_RE = re.compile(r"@([A-Za-z][A-Za-z0-9_]*)")


def _department_maps() -> tuple[dict[str, str], dict[str, str]]:
    """(department->monitor, agent->department), registry if importable."""
    try:
        from content_platform.agents.departments import DEPARTMENTS, MONITORS

        dept_monitor = {d: s["monitor"] for d, s in DEPARTMENTS.items()}
        agent_dept: dict[str, str] = {}
        for dept, seats in DEPARTMENTS.items():
            agent_dept[seats["maker"]] = dept
            agent_dept[seats["critic"]] = dept
        for monitor in MONITORS:
            agent_dept[monitor] = "monitor"
            dept_monitor.setdefault("monitor", monitor)
        if dept_monitor and agent_dept:
            return dept_monitor, agent_dept
    except Exception:
        pass
    return dict(FALLBACK_DEPARTMENT_MONITORS), dict(FALLBACK_AGENT_DEPARTMENTS)


def monitor_for(agent_or_department: str | None) -> str:
    """Department monitor responsible for an agent id or department name."""
    dept_monitor, agent_dept = _department_maps()
    if not agent_or_department:
        return "analytics_feedback"
    if agent_or_department in MONITOR_AGENTS:
        return agent_or_department
    dept = agent_dept.get(agent_or_department, agent_or_department)
    return dept_monitor.get(dept, "analytics_feedback")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_ts(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def extract_mentions(body: str, explicit: Iterable[str] | None = None) -> list[str]:
    seen: list[str] = []
    for name in list(explicit or []) + _MENTION_RE.findall(body or ""):
        name = str(name).lstrip("@").strip()
        if name and name not in seen:
            seen.append(name)
    return seen


def _normalize(raw: dict[str, Any]) -> dict[str, Any]:
    msg = {
        "id": str(raw.get("id") or uuid.uuid4().hex),
        "ts": str(raw.get("ts") or _iso(_now())),
        "author": str(raw.get("author") or "unknown"),
        "type": raw.get("type") if raw.get("type") in MESSAGE_TYPES else "message",
        "thread_id": raw.get("thread_id"),
        "mentions": [str(m).lstrip("@") for m in (raw.get("mentions") or [])],
        "body": str(raw.get("body") or ""),
        "status": str(raw.get("status") or "posted"),
        "owner": raw.get("owner"),
        "due": raw.get("due"),
        "meta": raw.get("meta") if isinstance(raw.get("meta"), dict) else {},
    }
    if not msg["thread_id"]:
        msg["thread_id"] = msg["id"]
    return msg


class AgentChannel:
    """Append-only JSONL channel. ``path`` is injectable for tests/runs."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else DEFAULT_CHANNEL_PATH

    # -- writing ---------------------------------------------------------
    def _append(self, msg: dict[str, Any]) -> dict[str, Any]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(msg, ensure_ascii=False, sort_keys=True) + "\n"
        with open(self.path, "a+", encoding="utf-8") as fh:
            if fcntl is not None:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                fh.write(line)  # one write: a line is never interleaved
                fh.flush()
                os.fsync(fh.fileno())
            finally:
                if fcntl is not None:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        return msg

    def post_message(
        self,
        author: str,
        body: str,
        type: str = "message",
        *,
        thread_id: str | None = None,
        mentions: Iterable[str] | None = None,
        status: str | None = None,
        owner: str | None = None,
        due: str | None = None,
        meta: dict[str, Any] | None = None,
        ts: str | datetime | None = None,
        id: str | None = None,
    ) -> dict[str, Any]:
        if type not in MESSAGE_TYPES:
            raise ValueError(f"type must be one of {sorted(MESSAGE_TYPES)}, got {type!r}")
        if not str(author).strip():
            raise ValueError("author is required")
        if not str(body).strip():
            raise ValueError("body is required")
        msg_id = id or uuid.uuid4().hex
        if status is None:
            status = "open" if type in {"task", "blocker", "action"} else "posted"
        return self._append(_normalize({
            "id": msg_id,
            "ts": _iso(parse_ts(ts) or _now()) if ts is not None else _iso(_now()),
            "author": author,
            "type": type,
            "thread_id": thread_id or msg_id,  # root message starts its thread
            "mentions": extract_mentions(str(body), mentions),
            "body": body,
            "status": status,
            "owner": owner,
            "due": due,
            "meta": meta or {},
        }))

    def reply(self, thread_id: str, author: str, body: str, **kwargs: Any) -> dict[str, Any]:
        """Post a reply inside an existing thread."""
        return self.post_message(author, body, thread_id=thread_id, **kwargs)

    def create_task(
        self,
        owner: str,
        title: str,
        due: str | None = None,
        *,
        author: str = MANAGEMENT_MONITOR,
        body: str | None = None,
        mentions: Iterable[str] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        text = body or title
        return self.post_message(
            author, text, type="task", owner=owner, due=due,
            mentions=list(mentions or []) + ([owner] if owner else []),
            meta={"title": title, **(meta or {})},
        )

    def create_blocker(
        self,
        author: str,
        body: str,
        *,
        owner: str | None = None,
        due: str | None = None,
        mentions: Iterable[str] | None = None,
        meta: dict[str, Any] | None = None,
        ts: str | datetime | None = None,
    ) -> dict[str, Any]:
        return self.post_message(
            author, body, type="blocker", owner=owner, due=due,
            mentions=mentions, meta=meta, ts=ts,
        )

    # -- reading ---------------------------------------------------------
    def read_channel(
        self,
        since: str | datetime | None = None,
        limit: int | None = None,
        thread: str | None = None,
        *,
        thread_id: str | None = None,
        type: str | None = None,
        author: str | None = None,
        mention: str | None = None,
    ) -> list[dict[str, Any]]:
        """Messages in log order; corrupt lines skipped, never fatal.

        ``since`` is an ISO timestamp/datetime (strictly after), or a
        message id watermark (everything after that message).
        """
        messages: list[dict[str, Any]] = []
        if self.path.exists():
            with open(self.path, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        raw = json.loads(line)
                    except (ValueError, TypeError):
                        continue  # corrupt/partial line: tolerate, keep going
                    if isinstance(raw, dict):
                        messages.append(_normalize(raw))
        if since is not None:
            since_dt = parse_ts(since)
            if since_dt is not None:
                messages = [m for m in messages
                            if (parse_ts(m["ts"]) or since_dt) > since_dt]
            else:  # message-id watermark
                ids = [m["id"] for m in messages]
                if str(since) in ids:
                    messages = messages[ids.index(str(since)) + 1:]
        wanted_thread = thread or thread_id
        if wanted_thread:
            messages = [m for m in messages if m["thread_id"] == wanted_thread]
        if type:
            messages = [m for m in messages if m["type"] == type]
        if author:
            messages = [m for m in messages if m["author"] == author]
        if mention:
            messages = [m for m in messages if mention.lstrip("@") in m["mentions"]]
        if limit is not None:
            messages = messages[-limit:] if limit > 0 else []
        return messages

    def get(self, message_id: str) -> dict[str, Any] | None:
        for msg in self.read_channel():
            if msg["id"] == message_id:
                return msg
        return None

    # -- derived state ---------------------------------------------------
    def _fold(self) -> dict[str, dict[str, Any]]:
        """Current task/blocker state after applying claim/assign/resolve events."""
        items: dict[str, dict[str, Any]] = {}
        for msg in self.read_channel():
            if msg["type"] in {"task", "blocker"}:
                items[msg["id"]] = dict(msg)
                continue
            meta = msg.get("meta") or {}
            target_id = meta.get("task_id") or meta.get("blocker_id") or meta.get("target_id")
            event = meta.get("event")
            if not target_id or target_id not in items or not event:
                continue
            item = items[target_id]
            if event == "claim":
                item["owner"] = msg.get("owner") or msg["author"]
                item["status"] = "claimed"
                item["claimed_by"] = item["owner"]
            elif event == "assign":
                item["owner"] = msg.get("owner") or meta.get("owner")
                if item["status"] in CLOSED_STATUSES:
                    item["status"] = "open"
            elif event in {"resolve", "complete", "close"}:
                item["status"] = "resolved" if item["type"] == "blocker" else "done"
                item["resolution"] = msg["body"]
                item["resolved_by"] = msg["author"]
            elif event == "status" and meta.get("status"):
                item["status"] = str(meta["status"])
            item.setdefault("events", []).append(msg["id"])
        return items

    def _open(self, kind: str, owner: str | None = None) -> list[dict[str, Any]]:
        out = [i for i in self._fold().values()
               if i["type"] == kind and i["status"] not in CLOSED_STATUSES]
        if owner:
            out = [i for i in out if i.get("owner") == owner]
        return sorted(out, key=lambda i: i["ts"])

    def open_tasks(self, owner: str | None = None) -> list[dict[str, Any]]:
        return self._open("task", owner)

    def open_blockers(self, owner: str | None = None) -> list[dict[str, Any]]:
        return self._open("blocker", owner)

    # -- actions on tasks/blockers ---------------------------------------
    def _event(self, target: dict[str, Any], author: str, body: str,
               event: str, *, owner: str | None = None,
               status: str = "posted", meta: dict[str, Any] | None = None,
               mentions: Iterable[str] | None = None) -> dict[str, Any]:
        key = "task_id" if target["type"] == "task" else "blocker_id"
        return self.post_message(
            author, body, type="action", thread_id=target["thread_id"],
            owner=owner, status=status, mentions=mentions,
            meta={key: target["id"], "target_id": target["id"],
                  "event": event, **(meta or {})},
        )

    def claim_task(self, task_id: str, agent: str) -> dict[str, Any]:
        task = self._fold().get(task_id)
        if task is None or task["type"] != "task":
            raise KeyError(f"no task {task_id!r} in channel")
        if task["status"] in CLOSED_STATUSES:
            raise ValueError(f"task {task_id!r} is already {task['status']}")
        event = self._event(
            task, agent, f"@{agent} claimed task: {task['body']}", "claim",
            owner=agent, status="claimed",
            mentions=[task["author"]] + ([task["owner"]] if task.get("owner") else []),
        )
        updated = self._fold()[task_id]
        updated["claim_message_id"] = event["id"]
        return updated

    def complete_task(self, task_id: str, by: str, note: str = "Done.") -> dict[str, Any]:
        task = self._fold().get(task_id)
        if task is None or task["type"] != "task":
            raise KeyError(f"no task {task_id!r} in channel")
        self._event(task, by, note, "complete", status="done")
        return self._fold()[task_id]

    def assign_blocker(self, blocker_id: str, owner: str,
                       by: str = MANAGEMENT_MONITOR,
                       reason: str = "") -> dict[str, Any]:
        blocker = self._fold().get(blocker_id)
        if blocker is None or blocker["type"] != "blocker":
            raise KeyError(f"no blocker {blocker_id!r} in channel")
        self._event(
            blocker, by,
            f"Blocker assigned to @{owner}." + (f" {reason}" if reason else ""),
            "assign", owner=owner, mentions=[owner, blocker["author"]],
            meta={"owner": owner},
        )
        return self._fold()[blocker_id]

    def resolve_blocker(self, blocker_id: str, resolution: str,
                        by: str) -> dict[str, Any]:
        blocker = self._fold().get(blocker_id)
        if blocker is None or blocker["type"] != "blocker":
            raise KeyError(f"no blocker {blocker_id!r} in channel")
        if blocker["status"] in CLOSED_STATUSES:
            return blocker  # idempotent: already resolved, no duplicate event
        event = self._event(
            blocker, by, resolution, "resolve", status="resolved",
            mentions=[blocker["author"]]
            + ([blocker["owner"]] if blocker.get("owner") else []),
        )
        updated = self._fold()[blocker_id]
        updated["resolution_message_id"] = event["id"]
        return updated

    # -- management monitor ----------------------------------------------
    def route_blockers(self, now: datetime | None = None) -> dict[str, Any]:
        """Assign unowned blockers; escalate only critical ones to the CEO.

        Owner choice: first mentioned agent (not the author), else the
        monitor of the blocker's department (``meta.department`` or the
        author's department). Critical = severity critical or age > 24h.
        Assignment/escalation are appended once, so re-running is safe.
        """
        now = now or _now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        dept_monitor, agent_dept = _department_maps()
        assigned: list[dict[str, Any]] = []

        for blocker in self.open_blockers():
            if blocker.get("owner"):
                continue
            mentioned = [m for m in blocker["mentions"] if m != blocker["author"]]
            if mentioned:
                owner, reason = mentioned[0], "mentioned agent owns it"
                if owner in dept_monitor:  # a department was mentioned
                    owner = dept_monitor[owner]
                    reason = "mentioned department's monitor owns it"
            elif blocker["author"] in MONITOR_AGENTS:
                owner = blocker["author"]
                reason = "raising monitor owns it"
            else:
                dept = (blocker.get("meta") or {}).get("department") \
                    or agent_dept.get(blocker["author"])
                owner = dept_monitor.get(str(dept), "analytics_feedback")
                reason = f"department monitor for {dept or 'unassigned'}"
            updated = self.assign_blocker(blocker["id"], owner, reason=reason)
            assigned.append({"blocker_id": blocker["id"], "owner": owner,
                             "reason": reason, "body": updated["body"]})

        already_escalated = {
            (m.get("meta") or {}).get("blocker_id")
            for m in self.read_channel()
            if (m.get("meta") or {}).get("event") == "escalate_ceo"
        }
        escalated: list[dict[str, Any]] = []
        for blocker in self.open_blockers():
            severity = str((blocker.get("meta") or {}).get("severity", "")).lower()
            created = parse_ts(blocker["ts"]) or now
            age_hours = max(0.0, (now - created).total_seconds() / 3600)
            reasons = []
            if severity == "critical":
                reasons.append("severity=critical")
            if age_hours > 24:
                reasons.append(f"open {age_hours:.1f}h (>24h)")
            if not reasons:
                continue
            entry = {
                "blocker_id": blocker["id"], "owner": blocker.get("owner"),
                "author": blocker["author"], "body": blocker["body"],
                "severity": severity or None, "age_hours": round(age_hours, 2),
                "reason": "; ".join(reasons), "due": blocker.get("due"),
                "thread_id": blocker["thread_id"],
            }
            escalated.append(entry)
            if blocker["id"] not in already_escalated:
                self._event(
                    blocker, MANAGEMENT_MONITOR,
                    f"Escalated to @{CEO}: {entry['reason']}. Owner "
                    f"@{blocker.get('owner')} keeps working it; CEO "
                    "decision needed only on the critical call.",
                    "escalate_ceo", owner=blocker.get("owner"),
                    mentions=[CEO] + ([blocker["owner"]] if blocker.get("owner") else []),
                    meta={"severity": severity or None, "age_hours": entry["age_hours"]},
                )
        return {
            "assigned": assigned,
            "escalated_ceo": escalated,
            "ceo_decisions": escalated,
            "open_blockers": self.open_blockers(),
            "routed_at": _iso(now),
        }


__all__ = [
    "AgentChannel", "DEFAULT_CHANNEL_PATH", "MESSAGE_TYPES",
    "MONITOR_AGENTS", "MANAGEMENT_MONITOR", "extract_mentions",
    "monitor_for", "parse_ts",
]
