"""Office OS: task board, SLA/escalation, CEO intake, reports, strategy,
self-healing rectify loops. Deterministic, free-model fallback list only,
no Muse inference at runtime. State = common channel JSONL (append-only).
"""
from __future__ import annotations
import json, re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from .org import AGENTS, DEPARTMENTS, MANAGERS

IST = timezone(timedelta(hours=5, minutes=30))
FREE_MODELS = [  # entirely free only; rotate per agent, mock last + loud
    "openrouter:free-router", "groq:free", "github-models:free", "local:kokoro/qwen-open-weights"]
SLA_HOURS = {"ceo": 24, "critical": 4, "blocker": 24, "task": 48, "strategy": 168}
ROUTE_KEYWORDS = [
    (r"poster|thumbnail|cover|design|colour|color", "visual_director"), (r"hook|title|opening", "hook_agent"),
    (r"research|news|trend|download|source", "topic_scout"), (r"copyright|licen[cs]e|legal", "qa_critic"),
    (r"quality|qa|frame|overlap|safe zone", "frame_qa_critic"), (r"voice|audio|music|caption", "voice_agent"),
    (r"pdf|dm|keyword|gumroad", "pdf_agent"), (r"publish|upload|instagram|facebook|threads", "publisher_agent"),
    (r"analytics|views|skip|followers|strategy", "analytics_feedback"), (r"script|story|content", "scriptwriter"),
    (r"animation|motion|edit|render", "motion_agent")]

def _read(channel_path: str | Path) -> list[dict[str, Any]]:
    p = Path(channel_path); out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try: out.append(json.loads(line))
            except ValueError: continue
    return out

def _append(channel_path: str | Path, msg: dict[str, Any]) -> dict[str, Any]:
    p = Path(channel_path); p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(msg, sort_keys=True) + "\n")
    return msg

def _now() -> datetime: return datetime.now(timezone.utc)
def _iso(dt: datetime) -> str: return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

def route_owner(text: str) -> str:
    low = (text or "").lower()
    m = re.search(r"@([a-z][a-z0-9_]*)", low)
    if m and m.group(1) in AGENTS: return m.group(1)
    for pattern, owner in ROUTE_KEYWORDS:
        if re.search(pattern, low): return owner
    return "analytics_feedback"  # management triage, never dropped

def ceo_intake(channel_path, text: str, source: str = "meet") -> dict[str, Any]:
    """CEO directive from Meet voice/chat, channel web, or GitHub issue.
    Overrides agent plans; manager assigns owner + SLA deadline in channel."""
    owner = route_owner(text)
    due = _now() + timedelta(hours=SLA_HOURS["ceo"])
    task = {"id": f"ceo-{int(_now().timestamp())}", "ts": _iso(_now()), "author": "ceo",
            "type": "task", "thread_id": None, "mentions": [owner],
            "body": f"@{owner} CEO directive via {source} (overrides plans): {text}",
            "status": "open", "owner": owner, "due": _iso(due),
            "meta": {"source": f"ceo_{source}", "priority": "ceo", "override": True,
                     "assigned_by": AGENTS[owner]["manager"]}}
    task["thread_id"] = task["id"]
    return _append(channel_path, task)

def task_board(channel_path) -> dict[str, Any]:
    msgs = _read(channel_path)
    closed = {m.get("meta", {}).get("task_id") for m in msgs
              if m.get("meta", {}).get("event") in {"resolved", "done", "closed"}}
    board: dict[str, list] = {"open": [], "overdue": [], "blockers": [], "done": []}
    for m in msgs:
        if m.get("type") not in {"task", "blocker", "action"}: continue
        item = {k: m.get(k) for k in ("id", "author", "type", "body", "owner", "due", "status")}
        if m["id"] in closed or m.get("status") in {"done", "resolved", "closed"}:
            board["done"].append(item); continue
        if m.get("type") == "blocker": board["blockers"].append(item)
        else: board["open"].append(item)
        try:
            if m.get("due") and datetime.fromisoformat(str(m["due"]).replace("Z", "+00:00")) < _now():
                board["overdue"].append(item)
        except ValueError: pass
    board["counts"] = {k: len(v) for k, v in board.items()}
    return board

def escalations(channel_path) -> list[dict[str, Any]]:
    """Overdue/critical -> manager first, CEO only critical or >24h overdue."""
    out = []
    for item in task_board(channel_path)["overdue"]:
        owner = item.get("owner") or "analytics_feedback"
        out.append({**item, "escalate_to": AGENTS.get(owner, {}).get("manager", "analytics_feedback"),
                    "ceo": bool(item.get("meta", {}).get("severity") == "critical")})
    return out

def standup_turns(channel_path) -> list[dict[str, Any]]:
    board = task_board(channel_path)
    turns = [{"agent": "analytics_feedback", "kind": "manager",
              "text": f"Standup. Target 5000 followers by January 1. Open tasks "
                      f"{board['counts']['open']}, blockers {board['counts']['blockers']}, "
                      f"overdue {board['counts']['overdue']}. CEO chairs, directives override plans."}]
    for dept, seats in DEPARTMENTS.items():
        for seat in (seats["maker"], seats["critic"]):
            mine = [t for t in board["open"] + board["blockers"] if t.get("owner") == seat]
            turns.append({"agent": seat, "kind": "blocker" if any(
                t["type"] == "blocker" for t in mine) else "agent",
                "text": f"{dept}: {seats['mission']}. "
                        + (f"Working: {mine[0]['body'][:120]}" if mine
                           else "No open task; next target from analytics/research strategy.")})
    for mgr in MANAGERS:
        turns.append({"agent": mgr, "kind": "manager",
                      "text": "Management: routing blockers, verifying done work, escalating only critical to CEO."})
    return turns

def report(channel_path, period: str = "daily",
           analytics_path: str | Path = "data/registry/analytics_history.json") -> str:
    board, msgs = task_board(channel_path), _read(channel_path)
    strategy = [m["body"] for m in msgs if m.get("type") == "strategy"][-5:]
    analytics = "analytics_history empty/missing: ingest job must populate before strategy claims"
    p = Path(analytics_path)
    if p.exists():
        try:
            recs = json.loads(p.read_text()).get("records", [])
            analytics = f"{len(recs)} measured reels in analytics_history"
        except (ValueError, AttributeError): pass
    lines = [f"# Office {period} report {_iso(_now())}",
             f"Tasks open={board['counts']['open']} blockers={board['counts']['blockers']} "
             f"overdue={board['counts']['overdue']} done={board['counts']['done']}",
             f"Analytics: {analytics}", "## Strategy updates"]
    lines += [f"- {s}" for s in strategy] or ["- none recorded; managers must post strategy from analytics/research"]
    lines += ["## Escalations"] + [f"- {e['id']} -> {e['escalate_to']}" for e in escalations(channel_path)] or ["- none"]
    return "\n".join(lines) + "\n"

def self_heal(channel_path, failure: str, *, attempt: Callable[[int, str], Any],
              verify: Callable[[Any], bool], max_rounds: int = 3) -> dict[str, Any]:
    """Failure -> owner rectifies with rotating FREE models -> verify -> loop.
    Never publish on unverified; CEO escalation only after max_rounds."""
    owner = route_owner(failure)
    for round_no in range(1, max_rounds + 1):
        model = FREE_MODELS[(round_no - 1) % len(FREE_MODELS)]
        try:
            result = attempt(round_no, model)
            if verify(result):
                _append(channel_path, {"id": f"heal-{int(_now().timestamp())}-{round_no}",
                    "ts": _iso(_now()), "author": owner, "type": "action", "thread_id": None,
                    "mentions": [owner], "body": f"Rectified + verified: {failure} (round {round_no}, {model})",
                    "status": "done", "owner": owner, "due": None,
                    "meta": {"source": "self_heal", "model": model}})
                return {"ok": True, "owner": owner, "rounds": round_no, "model": model}
        except Exception as exc:
            failure = f"{failure} | round {round_no} error: {exc}"
    _append(channel_path, {"id": f"heal-escalate-{int(_now().timestamp())}", "ts": _iso(_now()),
        "author": owner, "type": "blocker", "thread_id": None, "mentions": ["ceo", owner],
        "body": f"CEO escalation after {max_rounds} rectify rounds: {failure}",
        "status": "open", "owner": owner, "due": _iso(_now() + timedelta(hours=4)),
        "meta": {"source": "self_heal", "severity": "critical"}})
    return {"ok": False, "owner": owner, "rounds": max_rounds, "escalated": "ceo"}
