"""Python MCP server: AI agents + external connectors (stdlib only).

Owner instruction (19 Dec 2026): integrate Python MCP for external
connectors and AI agents, with department managers/groups and dynamic
agent scaling. This server is that integration point — any MCP client
(external AI agent, IDE, orchestrator) can:

- discover the agent registry (20 core agents, departments, managers,
  groups, skills, model fallback chains) via tools + resources;
- dispatch tasks to agents/departments — managers queue them and
  spawn capped worker replicas under overhead (agents/scaling.py);
- read/write the shared department blackboard and pair consensus;
- reach external connectors (GitHub, Drive, Postgres, browser, …)
  through the allowlisted registry in config/mcp_servers.json —
  disabled by default, credentials only via named env vars, never
  committed (integrations/mcp_client.py).

Protocol: MCP 2024-11-05, JSON-RPC 2.0 over stdio (newline-delimited),
tools + resources + prompts. No third-party dependency, so it runs
identically on GitHub Actions and locally:

    PYTHONPATH=src python3 -m content_platform.integrations.mcp_agent_server

Registered in config/mcp_servers.json as ``python-agent-mcp``.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from content_platform.agents.departments import (
    DEPARTMENTS, MONITORS, departments_as_dicts)
from content_platform.agents.registry import AGENTS, AGENTS_BY_ID
from content_platform.agents.scaling import (
    DEPARTMENT_MANAGER, MANAGER_GROUPS, AgentFleet)
from content_platform.agents.skills import load_registry
from content_platform.integrations.mcp_client import McpError, McpRegistry

REPO_ROOT = Path(__file__).resolve().parents[3]
FLEET = AgentFleet()
BLACKBOARD = FLEET.blackboard


def _connector_registry() -> McpRegistry:
    return McpRegistry.load(REPO_ROOT / "config" / "mcp_servers.json")


def _connectors() -> dict[str, Any]:
    registry = _connector_registry()
    return {
        "enabled": registry.enabled,
        "available": registry.available(),
        "servers": {name: {"enabled": bool(cfg.get("enabled")),
                           "purpose": cfg.get("purpose", ""),
                           "env_keys": cfg.get("env_keys", [])}
                    for name, cfg in registry.servers.items()},
        "note": "allowlist only; credentials via named env vars; "
                "enable per-server in config/mcp_servers.json",
    }


TOOLS = [
    {"name": "list_agents",
     "description": "20 core agents with department, manager, pair role, skills, model fallback chain",
     "inputSchema": {"type": "object", "properties": {
         "department": {"type": "string"}}}},
    {"name": "list_departments",
     "description": "Department groups with managers, members, queue and replica status",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "fleet_status",
     "description": "Managers, groups, active replicas, queue depth, scaling caps",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "dispatch_task",
     "description": "Queue a task for a core agent; its department manager scales replicas under overhead",
     "inputSchema": {"type": "object", "properties": {
         "agent_id": {"type": "string"}, "payload": {"type": "object"},
         "priority": {"type": "integer"}, "run": {"type": "boolean"}},
         "required": ["agent_id"]}},
    {"name": "dispatch_batch",
     "description": "Queue many tasks across agents/departments at once (burst scaling)",
     "inputSchema": {"type": "object", "properties": {
         "tasks": {"type": "array", "items": {"type": "object"}},
         "run": {"type": "boolean"}}, "required": ["tasks"]}},
    {"name": "run_pending",
     "description": "Execute queued tasks in parallel across replicas",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "task_status",
     "description": "Status/result of one dispatched task",
     "inputSchema": {"type": "object", "properties": {
         "task_id": {"type": "string"}}, "required": ["task_id"]}},
    {"name": "scale_down_idle",
     "description": "Retire idle replicas beyond one warm replica per agent",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "blackboard_post",
     "description": "Post a report/proposal/critique/decision to the shared blackboard",
     "inputSchema": {"type": "object", "properties": {
         "agent": {"type": "string"}, "kind": {"type": "string"},
         "summary": {"type": "string"}, "warnings": {"type": "integer"},
         "blockers": {"type": "integer"}}, "required": ["agent", "summary"]}},
    {"name": "blackboard_read",
     "description": "Read blackboard messages, optionally by department/agent",
     "inputSchema": {"type": "object", "properties": {
         "department": {"type": "string"}, "agent": {"type": "string"}}}},
    {"name": "department_status",
     "description": "Pair-consensus status for every department group",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "list_skills",
     "description": "All registered agent skills",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "list_connectors",
     "description": "External MCP connectors (allowlist, enabled state, required env keys)",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "connector_list_tools",
     "description": "List tools of an enabled external connector",
     "inputSchema": {"type": "object", "properties": {
         "connector": {"type": "string"}}, "required": ["connector"]}},
    {"name": "connector_call",
     "description": "Call a tool on an enabled external connector (allowlisted, env credentials)",
     "inputSchema": {"type": "object", "properties": {
         "connector": {"type": "string"}, "tool": {"type": "string"},
         "arguments": {"type": "object"}},
         "required": ["connector", "tool"]}},
    {"name": "poster_tool",
     "description": "Poster design MCP: render_poster/palette_contrast/suggest_palette/font_catalog/icon_catalog/thumbnail_score/ocr_check/asset_search/remove_background/design_poster (maker+critic loop)",
     "inputSchema": {"type": "object", "properties": {
         "tool": {"type": "string"}, "arguments": {"type": "object"}},
         "required": ["tool"]}},
    {"name": "channel_post",
     "description": "Post to common agent channel (message/task/blocker/decision)",
     "inputSchema": {"type": "object", "properties": {
         "author": {"type": "string"}, "body": {"type": "string"},
         "type": {"type": "string"}, "mentions": {"type": "array"}},
         "required": ["author", "body"]}},
    {"name": "channel_read",
     "description": "Read common agent channel / open tasks / open blockers",
     "inputSchema": {"type": "object", "properties": {
         "limit": {"type": "integer"}, "thread_id": {"type": "string"}}}},
    {"name": "standup_generate",
     "description": "Daily 16:00 IST standup: 20 agents target/done/blocker/need, managers, actions, minutes, TTS script, Meet link",
     "inputSchema": {"type": "object", "properties": {
         "date": {"type": "string"}, "meet_link": {"type": "string"}}}},
    {"name": "meet_tool",
     "description": "Meet facilitator MCP: meet_join/meet_speak/meet_chat_post/meet_chat_read/meet_listen_transcript/meet_present/meet_leave/meet_minutes (dry-run default)",
     "inputSchema": {"type": "object", "properties": {
         "tool": {"type": "string"}, "arguments": {"type": "object"}},
         "required": ["tool"]}},
    {"name": "ceo_directive",
     "description": "Parse CEO speech/chat into directives, assign owner+deadline in channel (overrides agent plans)",
     "inputSchema": {"type": "object", "properties": {
         "text": {"type": "string"}}, "required": ["text"]}},
    {"name": "research_tool",
     "description": "Internet research/download MCP: web_search/fetch_url/download_asset/extract_text/research_brief/share_research/latest_briefs/fetch_rss (free sources, SSRF+robots guarded, provenance recorded, briefs shared to common channel)",
     "inputSchema": {"type": "object", "properties": {
         "tool": {"type": "string"}, "arguments": {"type": "object"}},
         "required": ["tool"]}},
    {"name": "copyright_tool",
     "description": "Copyright QA MCP: copyright_check/copyright_rectify (licence allowlist, exact-phrase web search, similarity, trademark, music provenance; issues rectified by owner agent via channel, never kill reel)",
     "inputSchema": {"type": "object", "properties": {
         "tool": {"type": "string"}, "arguments": {"type": "object"}},
         "required": ["tool"]}},
    {"name": "autonomy_cycle",
     "description": "Detect failures/analytics drops, create owned channel tasks, gated fix loop, learn outcomes (no Muse inference)",
     "inputSchema": {"type": "object", "properties": {
         "dry_run": {"type": "boolean"}}}},
]

RESOURCES = [
    {"uri": "agents://registry", "name": "Agent registry",
     "description": "20 core agents, departments, managers, skills",
     "mimeType": "application/json"},
    {"uri": "agents://departments", "name": "Department groups",
     "description": "Groups, managers, members, consensus",
     "mimeType": "application/json"},
    {"uri": "agents://fleet", "name": "Fleet / scaling status",
     "description": "Replicas, queues, caps",
     "mimeType": "application/json"},
    {"uri": "agents://blackboard", "name": "Shared blackboard",
     "description": "Department collaboration message log",
     "mimeType": "application/json"},
    {"uri": "connectors://external", "name": "External connectors",
     "description": "Allowlisted external MCP servers",
     "mimeType": "application/json"},
    {"uri": "skills://registry", "name": "Skill registry",
     "description": "Registered agent skills",
     "mimeType": "application/json"},
]

PROMPTS = [
    {"name": "dispatch_to_department",
     "description": "Route a job to the right department group/manager",
     "arguments": [{"name": "job", "required": True}]},
    {"name": "scale_review",
     "description": "Review queue overhead and replica caps before a burst",
     "arguments": []},
]


def _agents(department: str | None = None) -> list[dict[str, Any]]:
    out = []
    for agent in AGENTS:
        record = agent.as_dict()
        dept = record["department"]
        record["manager"] = (agent.id if record["pair_role"] == "monitor"
                             else DEPARTMENT_MANAGER.get(dept, ""))
        record["manages"] = list(MANAGER_GROUPS.get(agent.id, ()))
        if department is None or dept == department:
            out.append(record)
    return out


def call_tool(name: str, args: dict[str, Any]) -> Any:
    try:
        if name == "list_agents":
            return {"agents": _agents(args.get("department")),
                    "core_agents": len(AGENTS)}
        if name == "list_departments":
            return {"departments": departments_as_dicts(),
                    "managers": {m: list(d)
                                 for m, d in MANAGER_GROUPS.items()},
                    "monitors": MONITORS,
                    "groups": FLEET.status()["departments"]}
        if name == "fleet_status":
            return FLEET.status()
        if name == "dispatch_task":
            agent_id = str(args.get("agent_id", ""))
            if agent_id not in AGENTS_BY_ID:
                return {"error": f"unknown agent {agent_id!r}",
                        "agents": sorted(AGENTS_BY_ID)}
            task = FLEET.dispatch(agent_id, args.get("payload") or {},
                                  int(args.get("priority", 5)))
            if args.get("run", True):
                FLEET.run_pending()
            return {"task": task.as_dict(),
                    "fleet": {"active_replicas": len(FLEET.replicas),
                              "queued_tasks": FLEET.status()["queued_tasks"]}}
        if name == "dispatch_batch":
            items = list(args.get("tasks") or [])
            unknown = [str(i.get("agent_id")) for i in items
                       if str(i.get("agent_id")) not in AGENTS_BY_ID]
            if unknown:
                return {"error": f"unknown agents {unknown}"}
            tasks = FLEET.dispatch_batch(items)
            if args.get("run", True):
                FLEET.run_pending()
            return {"tasks": [t.as_dict() for t in tasks],
                    "active_replicas": len(FLEET.replicas)}
        if name == "run_pending":
            return {"tasks": [t.as_dict() for t in FLEET.run_pending()]}
        if name == "task_status":
            task = FLEET.tasks.get(str(args.get("task_id", "")))
            return {"task": task.as_dict()} if task else {
                "error": "unknown task_id"}
        if name == "scale_down_idle":
            return {"retired": FLEET.scale_down_idle()}
        if name == "blackboard_post":
            return BLACKBOARD.post(str(args.get("agent", "")),
                                   str(args.get("kind") or "report"),
                                   str(args.get("summary", "")),
                                   int(args.get("warnings") or 0),
                                   int(args.get("blockers") or 0))
        if name == "blackboard_read":
            return {"messages": BLACKBOARD.read(args.get("department"),
                                                args.get("agent"))}
        if name == "department_status":
            return BLACKBOARD.department_status()
        if name == "list_skills":
            return {"skills": load_registry().get("skills", [])}
        if name == "list_connectors":
            return _connectors()
        if name == "connector_list_tools":
            with _connector_registry().connect(
                    str(args.get("connector", ""))) as client:
                return {"tools": client.list_tools()}
        if name == "connector_call":
            with _connector_registry().connect(
                    str(args.get("connector", ""))) as client:
                return {"result": client.call_tool(
                    str(args.get("tool", "")), args.get("arguments") or {})}
        if name == "poster_tool":
            from content_platform.poster_design import tools as poster_tools
            from content_platform.poster_design.agents import design_poster
            tool = str(args.get("tool", ""))
            if tool == "design_poster":
                return design_poster(args.get("arguments") or {})
            return poster_tools.call_tool(tool, args.get("arguments") or {})
        if name in {"channel_post", "channel_read", "standup_generate",
                    "ceo_directive"}:
            from content_platform.agent_channel.channel import AgentChannel
            channel = AgentChannel(REPO_ROOT / "data/agent_channel/channel.jsonl")
            if name == "channel_post":
                return channel.post_message(
                    str(args.get("author", "")), str(args.get("body", "")),
                    type=str(args.get("type") or "message"),
                    mentions=args.get("mentions") or [])
            if name == "channel_read":
                return {"messages": channel.read_channel(
                            limit=int(args.get("limit") or 50),
                            thread_id=args.get("thread_id")),
                        "open_tasks": channel.open_tasks(),
                        "open_blockers": channel.open_blockers()}
            if name == "standup_generate":
                from content_platform.agent_channel.standup import generate_standup
                return generate_standup(args.get("date"), channel,
                                        meet_link=args.get("meet_link"))
            from content_platform.autonomy.ceo import (assign_directives,
                                                       parse_ceo_directives)
            directives = parse_ceo_directives(str(args.get("text", "")),
                                              known_agents=set(AGENTS_BY_ID))
            return {"assigned": assign_directives(channel, directives)}
        if name == "meet_tool":
            from content_platform.autonomy import meet_bot
            return meet_bot.call_tool(str(args.get("tool", "")),
                                      args.get("arguments") or {})
        if name == "research_tool":
            from content_platform.research import tools as research_tools
            return research_tools.call_tool(str(args.get("tool", "")),
                                            args.get("arguments") or {})
        if name == "copyright_tool":
            from content_platform.copyright_qa import tools as copyright_tools
            return copyright_tools.call_tool(str(args.get("tool", "")),
                                             args.get("arguments") or {})
        if name == "autonomy_cycle":
            from content_platform.autonomy.loop import run_autonomy_cycle
            return run_autonomy_cycle(dry_run=bool(args.get("dry_run", True)))
    except (McpError, ValueError, KeyError) as exc:
        return {"error": str(exc)}
    return {"error": f"unknown tool {name}"}


def read_resource(uri: str) -> dict[str, Any]:
    data: Any
    if uri == "agents://registry":
        data = {"agents": _agents()}
    elif uri == "agents://departments":
        data = {"departments": departments_as_dicts(),
                "managers": {m: list(d) for m, d in MANAGER_GROUPS.items()},
                "consensus": BLACKBOARD.department_status()}
    elif uri == "agents://fleet":
        data = FLEET.status()
    elif uri == "agents://blackboard":
        data = BLACKBOARD.as_dict()
    elif uri == "connectors://external":
        data = _connectors()
    elif uri == "skills://registry":
        data = load_registry()
    else:
        return {"error": f"unknown resource {uri}"}
    return {"contents": [{"uri": uri, "mimeType": "application/json",
                          "text": json.dumps(data)}]}


def get_prompt(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "dispatch_to_department":
        text = (f"Job: {args.get('job', '')}\nRoute via list_departments: "
                "research/script→fact_check, design/editing→palette_agent, "
                "voice/caption_pdf→community_agent, qa/ops→"
                "analytics_feedback. Dispatch with dispatch_task; the "
                "manager scales replicas under overhead. Post the outcome "
                "to blackboard_post.")
    elif name == "scale_review":
        text = ("Call fleet_status. Check queued overhead vs caps "
                "(per-agent/per-department/global). Burst work goes "
                "through dispatch_batch; retire idle replicas with "
                "scale_down_idle. Never exceed caps — queue instead.")
    else:
        return {"error": f"unknown prompt {name}"}
    return {"messages": [{"role": "user",
                          "content": {"type": "text", "text": text}}]}


def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None
    params = msg.get("params") or {}
    if method == "initialize":
        result: Any = {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
            "serverInfo": {"name": "dataaimentor-python-agent-mcp",
                           "version": "1.0"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        out = call_tool(str(params.get("name", "")),
                        params.get("arguments") or {})
        result = {"content": [{"type": "text", "text": json.dumps(out)}],
                  "isError": isinstance(out, dict) and "error" in out}
    elif method == "resources/list":
        result = {"resources": RESOURCES}
    elif method == "resources/read":
        result = read_resource(str(params.get("uri", "")))
    elif method == "prompts/list":
        result = {"prompts": PROMPTS}
    elif method == "prompts/get":
        result = get_prompt(str(params.get("name", "")),
                            params.get("arguments") or {})
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"unknown method {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            response = handle(json.loads(line))
        except (ValueError, TypeError):
            continue
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
