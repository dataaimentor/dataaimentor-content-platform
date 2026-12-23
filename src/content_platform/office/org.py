"""Office org chart, departments, roles, MCP permission matrix, audit log.

Stdlib only, open-source/free only, no Muse inference at runtime.
Least privilege: every MCP tool call is checked against PERMISSIONS and
appended to an audit JSONL (who, tool, allowed, ts). CEO overrides all.
"""
from __future__ import annotations
import json, os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CEO = "ceo"
# department -> (maker, critic, manager/monitor, mission)
DEPARTMENTS: dict[str, dict[str, str]] = {
    "research":   {"maker": "topic_scout", "critic": "opportunity_scout", "manager": "fact_check",
                   "mission": "Internet research/download, cited briefs shared to channel"},
    "script":     {"maker": "hook_agent", "critic": "scriptwriter", "manager": "fact_check",
                   "mission": "Concrete mistake/number/receipt hooks, 85-140 word scripts"},
    "design":     {"maker": "visual_director", "critic": "uniqueness_agent", "manager": "palette_agent",
                   "mission": "1s poster, thumbnails, palettes, poster MCP maker/critic loop"},
    "editing":    {"maker": "storyboard_agent", "critic": "motion_agent", "manager": "palette_agent",
                   "mission": "Guides-lesson scenes, native visuals, animation, safe zones"},
    "voice":      {"maker": "voice_agent", "critic": "typography_agent", "manager": "community_agent",
                   "mission": "Kokoro voice, captions, spoken keyword outro"},
    "caption_pdf":{"maker": "caption_cta", "critic": "pdf_agent", "manager": "community_agent",
                   "mission": "Keyword first line, Gumroad/follow promo, per-reel PDF, comment-to-DM"},
    "qa":         {"maker": "qa_critic", "critic": "frame_qa_critic", "manager": "analytics_feedback",
                   "mission": "Frame QA + copyright QA rectify loop, never kill reel"},
    "ops":        {"maker": "publisher_agent", "critic": "archivist_agent", "manager": "analytics_feedback",
                   "mission": "Publish loop, analytics ingestion, archive, self-healing"},
}
MANAGERS = ("fact_check", "palette_agent", "community_agent", "analytics_feedback")
AGENTS: dict[str, dict[str, str]] = {}
for _dept, _s in DEPARTMENTS.items():
    for _role in ("maker", "critic"):
        AGENTS[_s[_role]] = {"department": _dept, "role": _role, "manager": _s["manager"]}
for _m in MANAGERS:
    AGENTS[_m] = {"department": "management", "role": "manager", "manager": CEO}
AGENTS[CEO] = {"department": "executive", "role": "ceo", "manager": CEO}

# MCP tool -> departments allowed (managers + CEO always allowed for read/route)
TOOLS = ("research_search", "research_fetch", "research_download", "poster_render",
         "poster_critique", "render_reel", "qa_frame", "qa_copyright", "analytics_read",
         "analytics_ingest", "publish_reel", "channel_post", "channel_read",
         "meet_join", "meet_speak", "meet_chat", "meet_listen", "meet_present",
         "code_pr", "code_test", "task_assign", "strategy_update")
PERMISSIONS: dict[str, set[str]] = {
    "research_search": {"research", "script", "qa"}, "research_fetch": {"research", "qa"},
    "research_download": {"research", "design"},
    "poster_render": {"design", "editing"}, "poster_critique": {"design", "qa"},
    "render_reel": {"editing", "design", "voice"},
    "qa_frame": {"qa", "editing"}, "qa_copyright": {"qa", "research"},
    "analytics_read": {"ops", "qa", "script", "design"}, "analytics_ingest": {"ops"},
    "publish_reel": {"ops"},  # only ops publishes; QA gate must pass first
    "channel_post": set(DEPARTMENTS) | {"management", "executive"},
    "channel_read": set(DEPARTMENTS) | {"management", "executive"},
    "meet_join": {"management", "executive"}, "meet_speak": set(DEPARTMENTS) | {"management"},
    "meet_chat": set(DEPARTMENTS) | {"management", "executive"},
    "meet_listen": {"management"}, "meet_present": {"management", "design"},
    "code_pr": {"ops", "editing", "qa"}, "code_test": {"ops", "qa", "editing"},
    "task_assign": {"management", "executive"},
    "strategy_update": {"management", "executive", "ops"},
}
AUDIT_PATH = Path(os.environ.get("OFFICE_AUDIT_PATH", "data/office/audit.jsonl"))

def org_chart() -> dict[str, Any]:
    return {"ceo": CEO, "managers": list(MANAGERS),
            "departments": {d: {**s, "agents": [s["maker"], s["critic"]]}
                            for d, s in DEPARTMENTS.items()},
            "agents": AGENTS, "standup": "16:00-16:30 Asia/Kolkata daily",
            "meet": os.environ.get("MEET_LINK", "https://meet.google.com/hsx-pwio-jyo")}

def allowed(agent: str, tool: str) -> bool:
    if agent == CEO:
        return tool in TOOLS
    info = AGENTS.get(agent)
    if not info or tool not in PERMISSIONS:
        return False
    if info["role"] == "manager" and tool in {
            "channel_post", "channel_read", "task_assign", "analytics_read",
            "meet_join", "meet_speak", "meet_chat", "meet_listen", "meet_present",
            "strategy_update"}:
        return True
    return info["department"] in PERMISSIONS[tool]

def audit(agent: str, tool: str, ok: bool, detail: str = "",
          path: str | Path | None = None) -> dict[str, Any]:
    rec = {"ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
           "agent": agent, "tool": tool, "allowed": ok, "detail": detail[:200]}
    p = Path(path) if path else AUDIT_PATH
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
    except OSError:
        pass  # audit must never break the office; healthcheck reports path
    return rec

def call_tool(agent: str, tool: str, fn, *args, audit_path=None, **kwargs):
    """Permission-checked MCP dispatch with audit. Raises PermissionError."""
    ok = allowed(agent, tool)
    audit(agent, tool, ok, "" if ok else "denied: least-privilege matrix", audit_path)
    if not ok:
        raise PermissionError(f"{agent} may not call {tool}")
    return fn(*args, **kwargs)
