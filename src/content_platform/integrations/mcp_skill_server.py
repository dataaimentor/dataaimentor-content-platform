"""Stdlib MCP server exposing ShotCraft/Remotion skills + department
collaboration (shared blackboard) to agents.

JSON-RPC 2.0 over stdio (newline-delimited), MCP 2024-11-05.
Tools: list_shots, get_recipe, storyboard, render_plan,
list_departments, list_skills, blackboard_post, blackboard_read,
department_status, pair_consensus.
Run: PYTHONPATH=src python -m content_platform.integrations.mcp_skill_server
"""
from __future__ import annotations
import json
import sys
from typing import Any

from content_platform.agents.departments import (
    DEPARTMENTS, MONITORS, Blackboard, departments_as_dicts,
)
from content_platform.agents.registry import AGENTS
from content_platform.agents.shotcraft import (
    frame_qa, get_recipe, list_shots, render_plan, storyboard,
)
from content_platform.agents.skills import load_registry

# Shared blackboard for this server process: department pairs post/read
# reports here exactly as MotionStudio does in-process.
BLACKBOARD = Blackboard()

TOOLS = [
    {"name": "list_shots", "description": "List ShotCraft shot recipe cards, optionally by category",
     "inputSchema": {"type": "object", "properties": {"category": {"type": "string"}}}},
    {"name": "get_recipe", "description": "Get one shot recipe card by id",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "storyboard", "description": "Map reel spec beats to shot recipes + frame QA",
     "inputSchema": {"type": "object", "properties": {"spec": {"type": "object"}}, "required": ["spec"]}},
    {"name": "render_plan", "description": "Remotion render plan from a storyboarded spec",
     "inputSchema": {"type": "object", "properties": {"spec": {"type": "object"}}, "required": ["spec"]}},
    {"name": "list_departments", "description": "8 departments (maker+critic pairs), 4 monitors, 20 core agents with skills",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "list_skills", "description": "All registered agent skills",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "blackboard_post", "description": "Post an agent report/proposal/critique to the shared department blackboard",
     "inputSchema": {"type": "object", "properties": {
         "agent": {"type": "string"}, "kind": {"type": "string"},
         "summary": {"type": "string"}, "warnings": {"type": "integer"},
         "blockers": {"type": "integer"}}, "required": ["agent", "summary"]}},
    {"name": "blackboard_read", "description": "Read blackboard messages, optionally by department/agent",
     "inputSchema": {"type": "object", "properties": {
         "department": {"type": "string"}, "agent": {"type": "string"}}}},
    {"name": "department_status", "description": "Pair-consensus status for every department",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "pair_consensus", "description": "Pair-consensus decision for one department (monitor arbitrates blockers)",
     "inputSchema": {"type": "object", "properties": {
         "department": {"type": "string"}}, "required": ["department"]}},
]

def call_tool(name: str, args: dict[str, Any]) -> Any:
    if name == "list_shots":
        return list_shots(args.get("category"))
    if name == "get_recipe":
        return get_recipe(str(args.get("id", ""))) or {"error": "unknown recipe"}
    if name == "storyboard":
        spec = dict(args.get("spec") or {})
        board = storyboard(spec)
        spec["storyboard"] = board
        return {"storyboard": board, "frame_qa_blockers": frame_qa(spec)}
    if name == "render_plan":
        return render_plan(dict(args.get("spec") or {}))
    if name == "list_departments":
        return {"departments": departments_as_dicts(), "monitors": MONITORS,
                "agents": [a.as_dict() for a in AGENTS]}
    if name == "list_skills":
        return {"skills": load_registry().get("skills", [])}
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
    if name == "pair_consensus":
        dept = str(args.get("department", ""))
        if dept not in DEPARTMENTS:
            return {"error": f"unknown department {dept}"}
        return BLACKBOARD.department_status()[dept]
    return {"error": f"unknown tool {name}"}

def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None
    if method == "initialize":
        result: Any = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                       "serverInfo": {"name": "shotcraft-remotion-skills", "version": "2.0"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg.get("params") or {}
        out = call_tool(str(params.get("name", "")), params.get("arguments") or {})
        result = {"content": [{"type": "text", "text": json.dumps(out)}]}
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
