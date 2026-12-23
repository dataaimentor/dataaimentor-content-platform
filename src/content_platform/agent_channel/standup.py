"""Daily 16:00 IST agent standup: minutes + TTS script from real state.

All 20 core agents report target / yesterday / today / blockers / needs,
derived from the agent channel (tasks, blockers, mentions) plus each
agent's registered role -- never invented progress: an agent with no
channel activity says so. The 4 monitors report as managers. Every open
blocker gets a cross-agent response action item with an owner and a
deadline. Only critical blockers (severity=critical or open > 24h)
reach the CEO decisions section.

Voice: a per-agent TTS script with rotating Kokoro voice names.
``synthesize_audio`` uses a local kokoro-onnx install + local model
files if present (free/open-source); otherwise it reports unavailable
honestly. Nothing here joins a Meet call or speaks into one -- the
Meet link is a header placeholder for humans/agents who can join.
"""
from __future__ import annotations

import json
import os
from datetime import date as _date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from content_platform.agent_channel.channel import (
    MONITOR_AGENTS, AgentChannel, monitor_for, parse_ts,
)

IST = ZoneInfo("Asia/Kolkata")
STANDUP_TIME_IST = "16:00 IST"
DEFAULT_MEET_LINK = "https://meet.google.com/hsx-pwio-jyo"  # daily 16:00-16:30 IST from 2026-12-24
MEET_LINK_PLACEHOLDER = DEFAULT_MEET_LINK
KOKORO_VOICES = ("am_michael", "af_heart", "am_adam", "af_bella",
                 "am_eric", "af_nicole", "am_liam", "af_sarah")

# Fallback roster mirrors agents/registry.py (used only if the registry
# cannot be imported); the registry is the source of truth when present.
_FALLBACK_AGENTS: tuple[tuple[str, str, str], ...] = (
    ("topic_scout", "TopicScout", "Rank archetypes/hook formulas from competitor patterns + analytics feedback"),
    ("opportunity_scout", "OpportunityScout", "Filter opportunity candidates to verified official listings with deadlines"),
    ("hook_agent", "HookAgent", "Generate and score candidate hooks, pick the strongest"),
    ("scriptwriter", "Scriptwriter", "Enforce 10-micro-scene structure, 28-45s, promise==delivered cards"),
    ("fact_check", "FactCheckAgent", "Forbidden phrases, unsupported claims, missing references"),
    ("visual_director", "VisualDirector", "Assign a living visual + motion plan to every scene; one focal element"),
    ("storyboard_agent", "StoryboardAgent", "ShotCraft: map every beat to a shot recipe before render"),
    ("uniqueness_agent", "UniquenessAgent", "Combinatorial uniqueness combination, anti-repeat re-roll"),
    ("typography_agent", "TypographyAgent", "Validate font pair and headline word budget for muted reading"),
    ("palette_agent", "PaletteAgent", "WCAG contrast of ink/primary on palette base"),
    ("motion_agent", "MotionAgent", "Motion density: >=3 simultaneous motions/scene, no static holds"),
    ("voice_agent", "VoiceAgent", "English voice-only narration plan, translation-safe"),
    ("caption_cta", "CaptionCtaAgent", "Keyword CTA first caption line, hook second, <=5 hashtags"),
    ("pdf_agent", "PdfAgent", "Per-Reel keyword PDF plan and generation hand-off"),
    ("qa_critic", "QaCritic", "Aggregate promise/muted-readability/clutter critics, publish-by-default"),
    ("frame_qa_critic", "FrameQaCritic", "ShotCraft frame QA: recipe per beat, opening/outro, clutter, holds"),
    ("analytics_feedback", "AnalyticsFeedbackAgent", "Score archetypes from saved metric snapshots, bias TopicScout"),
    ("community_agent", "CommunityAgent", "Pinned-comment + keyword-reply plan, save/share/follow ask check"),
    ("publisher_agent", "PublisherAgent", "Pre-publish readiness manifest; executor confirms actual publish"),
    ("archivist_agent", "ArchivistAgent", "Audit-completeness check + archive manifest"),
)
_MONITOR_OVERSEES: dict[str, list[str]] = {
    "fact_check": ["research", "script"],
    "palette_agent": ["design", "editing"],
    "community_agent": ["voice", "caption_pdf"],
    "analytics_feedback": ["qa", "ops"],
}


def load_agents(registry_path: str | Path | None = None) -> list[dict[str, Any]]:
    """The 20 agents: explicit registry JSON > live registry > fallback."""
    if registry_path:
        try:
            data = json.loads(Path(registry_path).read_text(encoding="utf-8"))
            rows = data.get("agents", data) if isinstance(data, dict) else data
            agents = [_agent_row(r) for r in rows if isinstance(r, dict)]
            if len(agents) == 20:
                return agents
        except Exception:
            pass
    try:
        from content_platform.agents.registry import AGENTS

        agents = [_agent_row(a) for a in AGENTS]
        if len(agents) == 20:
            return agents
    except Exception:
        pass
    return [_agent_row({"id": i, "name": n, "role": r})
            for i, n, r in _FALLBACK_AGENTS]


def _agent_row(raw: Any) -> dict[str, Any]:
    def get(key: str, default: Any = "") -> Any:
        if isinstance(raw, dict):
            return raw.get(key, default)
        return getattr(raw, key, default)

    agent_id = str(get("id"))
    try:
        department = str(get("department") or "")
    except Exception:
        department = ""
    if not department:
        from content_platform.agent_channel.channel import (
            FALLBACK_AGENT_DEPARTMENTS,
        )
        department = FALLBACK_AGENT_DEPARTMENTS.get(agent_id, "unassigned")
    monitor = agent_id if agent_id in MONITOR_AGENTS else monitor_for(agent_id)
    return {
        "agent": agent_id, "id": agent_id,
        "name": str(get("name") or agent_id),
        "role": str(get("role") or ""),
        "stage": str(get("stage") or ""),
        "department": department,
        "monitor": monitor,
        "is_monitor": agent_id in MONITOR_AGENTS,
    }


def _as_date(value: Any) -> _date:
    if value is None:
        return datetime.now(IST).date()
    if isinstance(value, datetime):
        return value.astimezone(IST).date() if value.tzinfo else value.date()
    if isinstance(value, _date):
        return value
    return _date.fromisoformat(str(value)[:10])


def _read_json_source(path: str | Path | None) -> dict[str, Any]:
    if not path:
        return {"path": None, "present": False}
    p = Path(path)
    if not p.exists():
        return {"path": str(p), "present": False}
    try:
        text = p.read_text(encoding="utf-8", errors="replace").strip()
        try:
            data = json.loads(text) if text else None
            records = data if isinstance(data, list) else \
                (data.get("records") or data.get("history") or []) \
                if isinstance(data, dict) else []
            return {"path": str(p), "present": True,
                    "records": len(records) if isinstance(records, list) else 0,
                    "keys": sorted(data)[:12] if isinstance(data, dict) else []}
        except ValueError:  # JSONL (e.g. ops alerts)
            lines = [json.loads(l) for l in text.splitlines()
                     if l.strip().startswith("{")]
            severities: dict[str, int] = {}
            for row in lines:
                if isinstance(row, dict):
                    sev = str(row.get("severity") or row.get("level") or "info")
                    severities[sev] = severities.get(sev, 0) + 1
            return {"path": str(p), "present": True, "records": len(lines),
                    "severities": severities}
    except Exception as exc:  # state sources are optional, never fatal
        return {"path": str(p), "present": True, "error": str(exc)}


def _channel_state(channel: Any, now: datetime) -> tuple[list, list, list, list]:
    """(messages, open_tasks, open_blockers, ceo_escalations)."""
    if channel is None:
        channel = AgentChannel()
    if isinstance(channel, (str, Path)):
        channel = AgentChannel(channel)
    if isinstance(channel, AgentChannel):
        routed = channel.route_blockers(now=now)  # management monitor pass
        return (channel.read_channel(), channel.open_tasks(),
                channel.open_blockers(), routed["escalated_ceo"])
    messages = list(channel or [])  # plain list of message dicts
    open_items = [m for m in messages if m.get("status") not in
                  {"done", "resolved", "closed", "cancelled"}]
    tasks = [m for m in open_items if m.get("type") == "task"]
    blockers = []
    escalations = []
    for m in open_items:
        if m.get("type") != "blocker":
            continue
        blocker = dict(m)
        if not blocker.get("owner"):
            mentioned = [x for x in blocker.get("mentions", [])
                         if x != blocker.get("author")]
            blocker["owner"] = mentioned[0] if mentioned else \
                monitor_for(blocker.get("author"))
        blockers.append(blocker)
        severity = str((blocker.get("meta") or {}).get("severity", "")).lower()
        created = parse_ts(blocker.get("ts")) or now
        age = max(0.0, (now - created).total_seconds() / 3600)
        if severity == "critical" or age > 24:
            escalations.append({
                "blocker_id": blocker["id"], "owner": blocker.get("owner"),
                "author": blocker.get("author"), "body": blocker["body"],
                "severity": severity or None, "age_hours": round(age, 2),
                "reason": "severity=critical" if severity == "critical"
                          else f"open {age:.1f}h (>24h)",
                "due": blocker.get("due"), "thread_id": blocker.get("thread_id"),
            })
    return messages, tasks, blockers, escalations


def _short(text: str, limit: int = 160) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def generate_standup(
    date: Any = None,
    channel: Any = None,
    *,
    analytics_history: str | Path | None = None,
    ops_alerts: str | Path | None = None,
    registry: str | Path | None = None,
    meet_link: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build the standup dict (with ``markdown`` and ``tts_script``)."""
    day = _as_date(date)
    standup_at = now or datetime.combine(day, time(16, 0), tzinfo=IST)
    if standup_at.tzinfo is None:
        standup_at = standup_at.replace(tzinfo=IST)
    messages, open_tasks, open_blockers, escalations = _channel_state(
        channel, standup_at.astimezone(timezone.utc))
    agents = load_agents(registry)
    yesterday = day - timedelta(days=1)

    def on_day(msg: dict, d: _date) -> bool:
        ts = parse_ts(msg.get("ts"))
        return bool(ts) and ts.astimezone(IST).date() == d

    analytics = _read_json_source(analytics_history)
    alerts = _read_json_source(ops_alerts)

    agent_rows: list[dict[str, Any]] = []
    for agent in agents:
        aid = agent["id"]
        mine_tasks = [t for t in open_tasks
                      if t.get("owner") == aid or t.get("author") == aid]
        mine_blockers = [b for b in open_blockers
                         if b.get("owner") == aid or b.get("author") == aid
                         or aid in b.get("mentions", [])]
        y_msgs = [m for m in messages if m.get("author") == aid
                  and on_day(m, yesterday)]
        t_msgs = [m for m in messages if m.get("author") == aid
                  and on_day(m, day)]
        awaiting = [m for m in messages if aid in m.get("mentions", [])
                    and m.get("author") != aid
                    and m.get("status") not in {"done", "resolved", "closed"}]

        target = f"Ship today's reel contribution — {_short(agent['role'], 120)}"
        if aid == "analytics_feedback" and analytics.get("present"):
            target += f" (analytics history: {analytics.get('records', 0)} records)"
        if y_msgs:
            yesterday_text = "; ".join(_short(m["body"], 100) for m in y_msgs[-3:])
        else:
            yesterday_text = ("No channel update recorded yesterday; "
                              f"role focus: {_short(agent['role'], 100)}")
        today_bits = [_short(t["body"], 100) for t in mine_tasks[:3]]
        today_bits += [_short(m["body"], 100) for m in t_msgs[-2:]
                       if m.get("type") not in {"task", "blocker"}]
        today_text = "; ".join(today_bits) if today_bits else \
            f"Run today's pipeline stage ({agent['stage'] or agent['department']}): " \
            f"{_short(agent['role'], 100)}"
        blocker_texts = [_short(b["body"]) for b in mine_blockers]
        needs = []
        for b in mine_blockers:
            if b.get("owner") == aid:
                needs.append(f"Unblock @{b['author']}: {_short(b['body'], 90)}")
            elif b.get("author") == aid:
                needs.append(f"Waiting on @{b.get('owner') or agent['monitor']}: "
                             f"{_short(b['body'], 90)}")
        if awaiting and not needs:
            needs.append(f"Respond to {len(awaiting)} mention(s) in channel")
        if not needs:
            needs.append(f"None — no blocker; monitor @{agent['monitor']} on call")
        agent_rows.append({
            **agent, "target": target, "yesterday": yesterday_text,
            "today": today_text, "blockers": blocker_texts, "needs": needs,
            "open_task_ids": [t["id"] for t in mine_tasks],
            "open_blocker_ids": [b["id"] for b in mine_blockers],
        })

    managers: list[dict[str, Any]] = []
    for monitor in MONITOR_AGENTS:
        row = next((a for a in agent_rows if a["id"] == monitor), None)
        oversees = _MONITOR_OVERSEES[monitor]
        dept_blockers = [b for b in open_blockers
                         if monitor_for(b.get("owner") or b.get("author")) == monitor
                         or b.get("owner") == monitor]
        dept_tasks = [t for t in open_tasks
                      if monitor_for(t.get("owner") or t.get("author")) == monitor]
        managers.append({
            "agent": monitor, "name": row["name"] if row else monitor,
            "oversees": oversees,
            "open_blockers": len(dept_blockers),
            "open_tasks": len(dept_tasks),
            "summary": (f"{len(dept_blockers)} open blocker(s), "
                        f"{len(dept_tasks)} open task(s) across "
                        f"{', '.join(oversees)}; arbitrate pair disagreements, "
                        "warn-not-block unless catastrophic."),
        })

    action_items: list[dict[str, Any]] = []
    for blocker in open_blockers:
        owner = blocker.get("owner") or monitor_for(blocker.get("author"))
        severity = str((blocker.get("meta") or {}).get("severity", "")).lower()
        if blocker.get("due"):
            deadline = str(blocker["due"])
        elif severity == "critical":
            deadline = (standup_at + timedelta(hours=4)).isoformat()
        else:
            deadline = (standup_at + timedelta(hours=24)).isoformat()
        action_items.append({
            "blocker_id": blocker["id"], "owner": owner,
            "monitor": monitor_for(owner), "raised_by": blocker.get("author"),
            "action": f"Respond in thread {blocker.get('thread_id')}: unblock "
                      f"\"{_short(blocker['body'], 110)}\" or escalate to "
                      f"@{monitor_for(owner)} with what is needed.",
            "deadline": deadline, "severity": severity or None,
            "thread_id": blocker.get("thread_id"),
        })

    link = meet_link or os.environ.get("MEET_LINK") or MEET_LINK_PLACEHOLDER
    tts_script = _tts_script(day, agent_rows, managers, action_items, escalations)
    standup: dict[str, Any] = {
        "date": day.isoformat(), "time": STANDUP_TIME_IST,
        "meet_link": link, "agents": agent_rows, "managers": managers,
        "action_items": action_items, "ceo_decisions": escalations,
        "open_tasks": open_tasks, "open_blockers": open_blockers,
        "state_sources": {"analytics_history": analytics, "ops_alerts": alerts},
        "tts_script": tts_script,
    }
    try:
        from .threads import standup_thread_summary
        ch = channel if hasattr(channel, "read_channel") else None
        if ch is None:
            from .channel import AgentChannel
            ch = AgentChannel()
        standup["task_threads"] = standup_thread_summary(ch)
    except Exception as exc:  # never break standup on thread summary
        standup["task_threads"] = {"open": [], "closed_count": 0,
                                   "markdown": f"threads unavailable: {exc}"}
    standup["markdown"] = render_markdown(standup)
    return standup


def _tts_script(day: _date, agents: list[dict], managers: list[dict],
                action_items: list[dict], escalations: list[dict]) -> list[dict]:
    lines = [{
        "agent": "management_monitor", "voice": KOKORO_VOICES[0],
        "text": f"Daily standup for {day.isoformat()}, four P M India time. "
                f"Twenty agents reporting. {len(action_items)} blocker "
                f"action item(s). {len(escalations)} critical item(s) for the CEO.",
    }]
    for i, agent in enumerate(agents):
        blocker = agent["blockers"][0] if agent["blockers"] else "No blockers."
        lines.append({
            "agent": agent["id"],
            "voice": KOKORO_VOICES[i % len(KOKORO_VOICES)],
            "text": _short(
                f"{agent['name']}. Yesterday: {agent['yesterday']} "
                f"Today: {agent['today']} Blocker: {blocker} "
                f"Need: {agent['needs'][0]}", 420),
        })
    for j, manager in enumerate(managers):
        lines.append({
            "agent": manager["agent"],
            "voice": KOKORO_VOICES[(len(agents) + j) % len(KOKORO_VOICES)],
            "text": f"Manager {manager['name']}, overseeing "
                    f"{' and '.join(manager['oversees'])}. {manager['summary']}",
        })
    return lines


def render_markdown(standup: dict[str, Any]) -> str:
    lines = [
        f"# Agent standup — {standup['date']} ({standup['time']})",
        "",
        f"- **Meet (MEET_LINK):** {standup['meet_link']}",
        f"- **Agents reporting:** {len(standup['agents'])} core agents, "
        f"{len(standup['managers'])} managers (monitors)",
        f"- **Open tasks:** {len(standup['open_tasks'])} · "
        f"**Open blockers:** {len(standup['open_blockers'])} · "
        f"**CEO decisions (critical only):** {len(standup['ceo_decisions'])}",
        "",
        "> Honest limit: this file + the TTS script are the standup record. "
        "No agent joins or speaks into the Meet call automatically; a human "
        "or a Meet-capable client uses the link, and the script can be "
        "synthesised locally with Kokoro (free) when installed.",
        "",
        "## Agents",
        "",
    ]
    for a in standup["agents"]:
        lines += [
            f"### {a['name']} (@{a['id']}) — {a['department']}, monitor @{a['monitor']}",
            f"- **Target:** {a['target']}",
            f"- **Yesterday:** {a['yesterday']}",
            f"- **Today:** {a['today']}",
            f"- **Blockers:** {'; '.join(a['blockers']) if a['blockers'] else 'None'}",
            f"- **Needs:** {'; '.join(a['needs'])}",
            "",
        ]
    lines += ["## Managers (monitors)", ""]
    for m in standup["managers"]:
        lines.append(f"- **{m['name']} (@{m['agent']})** oversees "
                     f"{', '.join(m['oversees'])}: {m['summary']}")
    lines += ["", "## Cross-agent responses (action items)", ""]
    if standup["action_items"]:
        lines += ["| Owner | Monitor | Action | Deadline |",
                  "|---|---|---|---|"]
        for item in standup["action_items"]:
            action = item["action"].replace("|", "\\|")
            lines.append(f"| @{item['owner']} | @{item['monitor']} | "
                         f"{action} | {item['deadline']} |")
    else:
        lines.append("No open blockers — no cross-agent action items.")
    lines += ["", "## CEO decisions needed (critical only)", ""]
    if standup["ceo_decisions"]:
        for d in standup["ceo_decisions"]:
            lines.append(f"- **{d['reason']}** — @{d.get('owner')} owns: "
                         f"{_short(d['body'])} (raised by @{d.get('author')})")
    else:
        lines.append("None. Non-critical blockers stay with owners/monitors.")
    tt = standup.get("task_threads") or {}
    if tt.get("markdown"):
        lines += ["", "## Task threads", tt["markdown"]]
    src = standup.get("state_sources") or {}
    lines += ["", "## State sources", ""]
    for name, info in src.items():
        lines.append(f"- {name}: {info.get('path') or 'not provided'} "
                     f"({'present, ' + str(info.get('records', 0)) + ' records' if info.get('present') else 'absent'})")
    lines.append("")
    return "\n".join(lines)


def write_minutes(out_dir: str | Path, standup: dict[str, Any] | None = None,
                  **generate_kwargs: Any) -> dict[str, str]:
    """Write standup-YYYY-MM-DD.md + .json + tts_script.json; return paths."""
    if standup is None:
        standup = generate_standup(**generate_kwargs)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    md_path = out / f"standup-{standup['date']}.md"
    json_path = out / f"standup-{standup['date']}.json"
    tts_path = out / "tts_script.json"
    md_path.write_text(standup["markdown"], encoding="utf-8")
    payload = {k: v for k, v in standup.items() if k != "markdown"}
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False,
                                    default=str) + "\n", encoding="utf-8")
    tts_path.write_text(json.dumps(standup["tts_script"], indent=2,
                                   ensure_ascii=False) + "\n", encoding="utf-8")
    return {"markdown": str(md_path), "json": str(json_path),
            "tts_script": str(tts_path)}


def synthesize_audio(tts_script: list[dict[str, Any]],
                     out_dir: str | Path) -> dict[str, Any]:
    """Optional local Kokoro TTS. Free only; graceful when unavailable.

    Needs kokoro-onnx installed plus local model/voices files
    (``KOKORO_MODEL`` / ``KOKORO_VOICES`` env, or kokoro-v1.0.onnx +
    voices-v1.0.bin in the working directory). Never downloads, never
    calls a paid API.
    """
    try:
        from kokoro_onnx import Kokoro  # type: ignore[import-not-found]
    except Exception as exc:
        return {"status": "unavailable", "files": [],
                "reason": f"kokoro-onnx not installed ({exc.__class__.__name__}); "
                          "TTS script is ready for a free local Kokoro run"}
    model = os.environ.get("KOKORO_MODEL", "kokoro-v1.0.onnx")
    voices = os.environ.get("KOKORO_VOICES", "voices-v1.0.bin")
    if not Path(model).exists() or not Path(voices).exists():
        return {"status": "unavailable", "files": [],
                "reason": "Kokoro model/voices files not found locally "
                          "(set KOKORO_MODEL/KOKORO_VOICES); not downloading"}
    try:
        import soundfile as sf  # type: ignore[import-not-found]
    except Exception:
        return {"status": "unavailable", "files": [],
                "reason": "soundfile not installed; cannot write WAV"}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    kokoro = Kokoro(model, voices)
    files: list[str] = []
    for i, line in enumerate(tts_script):
        samples, sample_rate = kokoro.create(
            line["text"], voice=line.get("voice", "am_michael"),
            speed=1.0, lang="en-us")
        path = out / f"{i:02d}-{line['agent']}.wav"
        sf.write(str(path), samples, sample_rate)
        files.append(str(path))
    return {"status": "ok", "files": files, "reason": "local kokoro-onnx"}


__all__ = ["generate_standup", "write_minutes", "render_markdown",
           "synthesize_audio", "load_agents", "KOKORO_VOICES",
           "MEET_LINK_PLACEHOLDER", "STANDUP_TIME_IST"]
