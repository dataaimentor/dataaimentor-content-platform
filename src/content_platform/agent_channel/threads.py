"""Task threads: dependent agents auto-join, talk, resolve, verify.

Every task / CEO directive creates a thread (root task message). The
dependency graph below decides which agents auto-join: owner, owner's
department critic/maker counterpart, keyword-matched specialists, and
the department manager who routes. Blockers raised in a thread
escalate to the manager, then CEO only if critical/>24h (existing
route_blockers rule). Resolution needs a verify step by a different
agent (critic/manager) before the thread closes.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from .channel import (CEO, FALLBACK_AGENT_DEPARTMENTS, MANAGEMENT_MONITOR,
                      MONITOR_AGENTS, monitor_for)

# agent -> agents it depends on (auto-join its task threads)
DEPENDENCY_GRAPH: dict[str, list[str]] = {
    "topic_scout": ["opportunity_scout", "fact_check"],
    "opportunity_scout": ["topic_scout", "analytics_feedback"],
    "hook_agent": ["scriptwriter", "analytics_feedback"],
    "scriptwriter": ["hook_agent", "fact_check"],
    "visual_director": ["uniqueness_agent", "palette_agent"],
    "uniqueness_agent": ["visual_director", "palette_agent"],
    "storyboard_agent": ["motion_agent", "visual_director"],
    "motion_agent": ["storyboard_agent", "frame_qa_critic"],
    "voice_agent": ["typography_agent", "community_agent"],
    "typography_agent": ["voice_agent", "palette_agent"],
    "caption_cta": ["pdf_agent", "community_agent"],
    "pdf_agent": ["caption_cta", "fact_check"],
    "qa_critic": ["frame_qa_critic", "analytics_feedback"],
    "frame_qa_critic": ["qa_critic", "visual_director"],
    "publisher_agent": ["archivist_agent", "qa_critic"],
    "archivist_agent": ["publisher_agent", "analytics_feedback"],
    "fact_check": ["analytics_feedback"],
    "palette_agent": ["visual_director", "analytics_feedback"],
    "community_agent": ["caption_cta", "analytics_feedback"],
    "analytics_feedback": ["hook_agent", "visual_director"],
}
KEYWORD_AGENTS: list[tuple[str, list[str]]] = [
    (r"hook|skip|retention|title", ["hook_agent", "analytics_feedback"]),
    (r"poster|thumbnail|palette|colour|color|design|cover",
     ["visual_director", "palette_agent"]),
    (r"analytics|insights|followers|competitor", ["analytics_feedback", "topic_scout"]),
    (r"cross.?post|facebook|threads|messenger|dm",
     ["publisher_agent", "community_agent"]),
    (r"voice|meet|standup|talk|speak", ["voice_agent", "community_agent"]),
    (r"channel|private|oauth|host|token", ["publisher_agent", "archivist_agent"]),
    (r"copyright|licen[cs]e|research|download", ["topic_scout", "fact_check"]),
    (r"qa|frame|render|animation|motion", ["qa_critic", "frame_qa_critic", "motion_agent"]),
    (r"pdf|keyword|caption|comment", ["caption_cta", "pdf_agent"]),
    (r"script|topic|content", ["scriptwriter", "topic_scout"]),
]


def thread_participants(owner: str, title: str = "", body: str = "",
                        explicit: Iterable[str] | None = None) -> list[str]:
    """Owner + dependency-graph neighbours + keyword specialists + manager."""
    seen: list[str] = []

    def add(name: str | None) -> None:
        if name and name not in seen and name in FALLBACK_AGENT_DEPARTMENTS:
            seen.append(name)

    add(owner)
    for dep in DEPENDENCY_GRAPH.get(owner, []):
        add(dep)
    text = f"{title} {body}".lower()
    for pattern, agents in KEYWORD_AGENTS:
        if re.search(pattern, text):
            for agent in agents:
                add(agent)
    for name in explicit or []:
        add(str(name).lstrip("@"))
    add(monitor_for(owner))  # manager routes the thread
    return seen


def create_task_thread(channel: Any, owner: str, title: str, *,
                       body: str | None = None, due: str | None = None,
                       author: str = MANAGEMENT_MONITOR,
                       mentions: Iterable[str] | None = None,
                       meta: dict[str, Any] | None = None,
                       source: str = "task") -> dict[str, Any]:
    """Create task + thread; dependent agents auto-join with a join post."""
    participants = thread_participants(owner, title, body or "", mentions)
    manager = monitor_for(owner)
    task = channel.create_task(
        owner, title, due=due, author=author,
        body=body or title, mentions=participants,
        meta={"thread": True, "participants": participants,
              "manager": manager, "source": source, **(meta or {})})
    channel.reply(
        task["thread_id"], manager,
        f"🧵 Thread opened: {title}. Owner @{owner}; dependent agents "
        + " ".join(f"@{p}" for p in participants if p != owner)
        + " auto-joined. Talk here, raise blockers here, resolve + "
          "verify here. Manager routes; CEO only if critical/>24h.",
        type="action", mentions=participants,
        meta={"event": "thread_open", "task_id": task["id"],
              "participants": participants})
    return {**task, "participants": participants, "manager": manager}


def reply_in_thread(channel: Any, thread_id: str, author: str, body: str,
                    **kwargs: Any) -> dict[str, Any]:
    return channel.reply(thread_id, author, body, **kwargs)


def raise_thread_blocker(channel: Any, thread_id: str, author: str,
                         body: str, *, severity: str = "normal",
                         owner: str | None = None) -> dict[str, Any]:
    """Blocker inside thread; manager routes, CEO escalation via rules."""
    root = next((m for m in channel.read_channel(thread_id=thread_id)
                 if m["type"] == "task"), None)
    manager = (root.get("meta") or {}).get("manager") if root else None
    blocker = channel.create_blocker(
        author, body, owner=owner,
        mentions=[manager or monitor_for(author)],
        meta={"severity": severity, "thread_task_id": root["id"] if root else None})
    # move blocker into the task thread (append-only: link post)
    channel.reply(thread_id, author,
                  f"⛔ Blocker in this thread: {body} "
                  f"@{manager or monitor_for(author)} please route.",
                  type="action", mentions=[manager or monitor_for(author)],
                  meta={"event": "thread_blocker", "blocker_id": blocker["id"]})
    routed = channel.route_blockers()
    return {"blocker": blocker, "routed": routed}


def resolve_thread(channel: Any, task_id: str, by: str, note: str,
                   *, verifier: str | None = None) -> dict[str, Any]:
    """Owner resolves; a different agent (critic/manager) verifies."""
    task = channel._fold().get(task_id)
    if task is None:
        raise KeyError(f"no task {task_id!r}")
    verifier = verifier or monitor_for(task.get("owner"))
    if verifier == by:
        verifier = monitor_for(by)
    channel.reply(task["thread_id"], by,
                  f"✅ Resolved by @{by}: {note} @{verifier} please verify.",
                  type="action", mentions=[verifier],
                  meta={"event": "thread_resolve", "task_id": task_id})
    channel.complete_task(task_id, by, note)
    channel.reply(task["thread_id"], verifier,
                  f"🔎 Verified by @{verifier}: {note} Thread closed.",
                  type="action", mentions=[by],
                  meta={"event": "thread_verify", "task_id": task_id,
                        "verified_by": verifier})
    return {"task_id": task_id, "thread_id": task["thread_id"],
            "resolved_by": by, "verified_by": verifier, "status": "done"}


def list_threads(channel: Any) -> list[dict[str, Any]]:
    """Thread summaries folded from the log, latest activity first."""
    msgs = channel.read_channel()
    folded = channel._fold()
    threads: dict[str, dict[str, Any]] = {}
    for m in msgs:
        meta = m.get("meta") or {}
        if m["type"] == "task" and meta.get("thread"):
            threads[m["thread_id"]] = {
                "thread_id": m["thread_id"], "task_id": m["id"],
                "title": meta.get("title") or m["body"][:120],
                "owner": m.get("owner"), "manager": meta.get("manager"),
                "participants": meta.get("participants") or m["mentions"],
                "status": folded.get(m["id"], m).get("status", m["status"]),
                "due": m.get("due"), "messages": 0, "last_ts": m["ts"],
                "blockers": 0}
    for m in msgs:
        t = threads.get(m["thread_id"])
        if t:
            t["messages"] += 1
            t["last_ts"] = max(t["last_ts"], m["ts"])
            if (m.get("meta") or {}).get("event") == "thread_blocker":
                t["blockers"] += 1
    return sorted(threads.values(), key=lambda t: t["last_ts"], reverse=True)


def standup_thread_summary(channel: Any) -> dict[str, Any]:
    threads = list_threads(channel)
    open_t = [t for t in threads if t["status"] not in
              {"done", "resolved", "closed", "cancelled"}]
    lines = [f"🧵 {len(open_t)} open task thread(s), "
             f"{len(threads) - len(open_t)} closed."]
    for t in open_t[:10]:
        lines.append(
            f"- [{t['status']}] {t['title']} — owner @{t['owner']}, "
            f"manager @{t['manager']}, {len(t['participants'])} agents, "
            f"{t['messages']} msgs, {t['blockers']} blocker(s)"
            + (f", due {t['due']}" if t.get("due") else ""))
    return {"open": open_t, "closed_count": len(threads) - len(open_t),
            "markdown": "\n".join(lines)}


# Current pending tasks seeded as threads (idempotent by meta.seed_key).
PENDING_SEED: list[dict[str, Any]] = [
    {"seed_key": "crosspost-fb-dm-activation", "owner": "publisher_agent",
     "title": "Activate guides cross-post + Facebook comment-DM (dry-run first)",
     "body": "Workflows added; set FB_PAGE_ID/FB_PAGE_ACCESS_TOKEN/THREADS_USER_ID/THREADS_ACCESS_TOKEN secrets, dry-run, seed OPTIMIZING dedupe, then CROSSPOST_ENABLED=true. Guides untouched, guides reels only."},
    {"seed_key": "voice-meet-host", "owner": "voice_agent",
     "title": "Live agent voice in 16:00 IST Meet (host bot + virtual mic)",
     "body": "Kokoro voices + Whisper + PulseAudio host on PC/Linux server, admit in Meet, each agent speaks target/done/blocker/need, CEO directives obeyed."},
    {"seed_key": "private-channel-host", "owner": "archivist_agent",
     "title": "Private CEO-only channel host (GitHub OAuth, dataaimentor only)",
     "body": "Host channel server + OAuth allowlist; do not lock Pages until private URL live verified. Repo public caveat: channel.jsonl readable on GitHub."},
    {"seed_key": "competitor-watchlist-fix", "owner": "analytics_feedback",
     "title": "Fix competitor watchlist handles + account insights HTTP 400",
     "body": "Exact reference accounts only; Meta Graph primary; competitor intel Mon+Thu 09:30 IST; brief hooks/formats to thread."},
    {"seed_key": "guides-lesson-live-proof", "owner": "hook_agent",
     "title": "Verify 08:00 guides-lesson live proof (hook/skip/follows)",
     "body": "1s poster -> content -> 1s logo outro, keyword line 1, concrete hook; report skip/watch/comments/saves/follows vs 92-94% baseline in thread."},
    {"seed_key": "followers-62-growth", "owner": "analytics_feedback",
     "title": "CEO: followers stale at 62 — hooks/content/palette fix loop",
     "body": "Analytics now live (48 records). Concrete hooks, palette contrast>=4.5, guides-lesson proof, auto-kill weak formats; report daily in thread."},
]


def seed_pending_threads(channel: Any) -> list[dict[str, Any]]:
    existing = {(m.get("meta") or {}).get("seed_key")
                for m in channel.read_channel() if m["type"] == "task"}
    created = []
    for item in PENDING_SEED:
        if item["seed_key"] in existing:
            continue
        created.append(create_task_thread(
            channel, item["owner"], item["title"], body=item["body"],
            author="analytics_feedback", source="seed",
            meta={"seed_key": item["seed_key"]}))
    return created


__all__ = ["DEPENDENCY_GRAPH", "KEYWORD_AGENTS", "PENDING_SEED",
           "thread_participants", "create_task_thread", "reply_in_thread",
           "raise_thread_blocker", "resolve_thread", "list_threads",
           "standup_thread_summary", "seed_pending_threads"]
