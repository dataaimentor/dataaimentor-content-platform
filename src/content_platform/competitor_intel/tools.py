"""MCP dispatch: competitor_tool (analytics_feedback/topic_scout seats)."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from .core import (WATCHLIST, analyze_account, build_brief,
                   fetch_business_discovery, fetch_watchlist, own_summary,
                   public_tool_status, share_to_channel)

TOOLS = ["watchlist", "fetch_competitor", "analyze_watchlist",
         "competitor_brief", "share_competitor_brief", "own_summary",
         "public_tool_status"]

def call_tool(tool: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    if tool == "watchlist":
        return {"watchlist": WATCHLIST}
    if tool == "public_tool_status":
        return public_tool_status()
    if tool == "fetch_competitor":
        acct = fetch_business_discovery(str(args["username"]),
                                        int(args.get("limit") or 25))
        return {"account": acct, "analysis": analyze_account(acct)}
    if tool == "own_summary":
        path = Path(args.get("history_path")
                    or "data/registry/analytics_history.json")
        records = (json.loads(path.read_text()).get("records", [])
                   if path.exists() else [])
        return own_summary(records, args.get("followers"))
    if tool in {"analyze_watchlist", "competitor_brief",
                "share_competitor_brief"}:
        accounts, errors = fetch_watchlist(args.get("usernames"),
                                           int(args.get("limit") or 25))
        analyses = [analyze_account(a) for a in accounts]
        own = call_tool("own_summary", args)
        brief = build_brief(analyses, own)
        if errors:
            brief += f"\nErrors (loud): {errors}"
        out: dict[str, Any] = {"analyses": analyses, "errors": errors,
                               "own": own, "brief": brief}
        if tool == "share_competitor_brief":
            out["shared"] = share_to_channel(
                Path(args.get("channel_path")
                     or "data/agent_channel/channel.jsonl"), brief, analyses)
        return out
    return {"error": f"unknown competitor tool {tool!r}; tools={TOOLS}"}
