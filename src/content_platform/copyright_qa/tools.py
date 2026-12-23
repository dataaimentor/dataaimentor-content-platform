"""MCP tool dispatch for copyright QA: copyright_tool."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .checker import CopyrightQAAgent
from .rectify import rectify_loop

TOOLS = ["copyright_check", "copyright_rectify"]


def call_tool(tool: str, args: dict[str, Any] | None = None,
              channel=None) -> dict[str, Any]:
    args = args or {}
    reel = args.get("reel") or {}
    if tool == "copyright_check":
        return CopyrightQAAgent().check(reel)
    if tool == "copyright_rectify":
        if channel is None and args.get("channel_path"):
            from content_platform.agent_channel.channel import AgentChannel
            channel = AgentChannel(Path(args["channel_path"]))
        return rectify_loop(reel, channel=channel,
                            max_rounds=int(args.get("max_rounds") or 3))
    return {"error": f"unknown copyright tool {tool!r}; tools={TOOLS}"}
