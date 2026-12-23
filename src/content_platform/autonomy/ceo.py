"""CEO directive flow: CEO speech/chat -> owned task -> execution -> verified report.

The CEO (user) chairs the 16:00 IST standup. Every agent speaks a named
turn (target/done/blocker/need); CEO directives parsed from speech/chat
override agent plans: a management agent assigns owner + deadline in the
common channel, the owner executes via pipeline/tools, verifies, and
reports completion/blocker in the channel and at the next standup.
No Muse inference at runtime: parsing is deterministic, execution is
injected (pipeline/tool callables), verification is explicit.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

IST = timezone(timedelta(hours=5, minutes=30))
_AGENT_RE = re.compile(r"@([a-z][a-z0-9_]*)")
_BY_RE = re.compile(r"\bby\s+(tomorrow|today|eod|\d{1,2}(?::\d{2})?\s*(?:am|pm)?|"
                    r"\d{4}-\d{2}-\d{2})\b", re.I)
_URGENT = ("urgent", "asap", "priority", "immediately", "now", "override",
           "stop", "first")


def _deadline(text: str, now: datetime | None = None) -> str:
    now = now or datetime.now(IST)
    match = _BY_RE.search(text)
    token = (match.group(1).lower() if match else "")
    if token == "tomorrow":
        due = (now + timedelta(days=1)).replace(hour=16, minute=0)
    elif token in {"today", "eod"}:
        due = now.replace(hour=23, minute=59)
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", token):
        due = datetime.fromisoformat(token).replace(hour=16, tzinfo=IST)
    elif token:
        due = now.replace(hour=16, minute=0)
        if due <= now:
            due += timedelta(days=1)
    else:  # default: verified at next standup
        due = (now + timedelta(days=1)).replace(hour=16, minute=0)
    return due.isoformat()


def parse_ceo_directives(text: str, *, known_agents: Any = None,
                         now: datetime | None = None) -> list[dict[str, Any]]:
    """Parse CEO speech/chat into directives. One per sentence/line that
    mentions an agent or carries an imperative assignment."""
    known = set(known_agents or [])
    directives = []
    for chunk in re.split(r"[\n.;]+", text or ""):
        chunk = chunk.strip()
        if len(chunk) < 4:
            continue
        mentions = [m for m in _AGENT_RE.findall(chunk.lower())
                    if not known or m in known]
        imperative = bool(re.match(
            r"(?:please\s+)?(?:do|fix|ship|make|create|stop|start|check|"
            r"update|publish|redo|kill|add|remove|ensure)\b", chunk, re.I))
        if not mentions and not imperative:
            continue
        directives.append({
            "owner": mentions[0] if mentions else None,
            "directive": chunk,
            "due": _deadline(chunk, now),
            "priority": "ceo",
            "override": any(w in chunk.lower() for w in _URGENT),
            "source": "ceo_standup",
        })
    return directives


def assign_directives(channel: Any, directives: list[dict[str, Any]], *,
                      manager: str = "analytics_feedback",
                      default_owner: str = "publisher_agent") -> list[dict]:
    """Management agent assigns each directive in the common channel.
    CEO priority overrides agent plans (meta.priority='ceo')."""
    assigned = []
    for directive in directives:
        owner = directive.get("owner") or default_owner
        from content_platform.agent_channel.threads import create_task_thread
        task = create_task_thread(
            channel, owner, f"[CEO] {directive['directive']}"[:180],
            author=manager, due=directive.get("due"), source="ceo_directive",
            body=(f"@{owner} CEO directive (overrides agent plans): "
                  f"{directive['directive']}. Dependent agents auto-joined "
                  "this thread. Execute, verify, report in thread + "
                  "next standup."),
            meta={"priority": "ceo",
                  "override": bool(directive.get("override")),
                  "assigned_by": manager})
        try:
            channel.claim_task(task["id"], owner)
        except Exception:
            pass
        assigned.append({**directive, "owner": owner,
                         "task_id": task["id"], "thread_id": task["thread_id"],
                         "participants": task.get("participants"),
                         "assigned_by": manager})
    return assigned


def execute_and_verify(channel: Any, assigned: list[dict[str, Any]], *,
                       executor: Callable[[dict], Any],
                       verifier: Callable[[dict, Any], Any] | None = None,
                       ) -> list[dict[str, Any]]:
    """Owner executes via pipeline/tools; result verified; completion or
    blocker reported in channel (and therefore next standup)."""
    reports = []
    for item in assigned:
        owner = item["owner"]
        try:
            result = executor(item)
            ok = bool(verifier(item, result)) if verifier else \
                not (isinstance(result, dict) and result.get("error"))
        except Exception as exc:  # execution failure = blocker, reported
            result, ok = {"error": str(exc)}, False
        if ok:
            body = (f"@{owner} CEO directive done + verified: "
                    f"{item['directive']} (task {item['task_id']}).")
            status = "verified"
            try:
                channel.resolve_blocker(item["task_id"], body, by=owner)
            except Exception:
                pass
        else:
            body = (f"Blocker: CEO directive not verified: "
                    f"{item['directive']} — {result}")
            status = "blocked"
        channel.post_message(owner, body, type="action",
                             mentions=[owner],
                             meta={"source": "ceo_directive_report",
                                   "task_id": item["task_id"],
                                   "status": status})
        reports.append({**item, "status": status, "result": result})
    return reports


def run_ceo_directive_flow(channel: Any, ceo_text: str, *,
                           executor: Callable[[dict], Any],
                           verifier: Callable[[dict, Any], Any] | None = None,
                           known_agents: Any = None) -> dict[str, Any]:
    directives = parse_ceo_directives(ceo_text, known_agents=known_agents)
    assigned = assign_directives(channel, directives)
    reports = execute_and_verify(channel, assigned, executor=executor,
                                 verifier=verifier)
    return {"directives": directives, "assigned": assigned,
            "reports": reports,
            "verified": sum(r["status"] == "verified" for r in reports),
            "blocked": sum(r["status"] == "blocked" for r in reports)}
