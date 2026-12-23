"""MCP tool dispatch for research agents: research_tool."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .extract import extract
from .net import fetch_url
from .scout import ResearchScout, latest_briefs
from .search import fetch_rss, web_search
from .store import ResearchStore

TOOLS = ["web_search", "fetch_url", "download_asset", "extract_text",
         "research_brief", "share_research", "latest_briefs", "fetch_rss"]


def call_tool(tool: str, args: dict[str, Any] | None = None,
              channel=None) -> dict[str, Any]:
    args = args or {}
    store = ResearchStore(args.get("store_root"))
    if tool == "web_search":
        return web_search(str(args["query"]), limit=int(args.get("limit") or 10),
                          providers=args.get("providers"))
    if tool == "fetch_url":
        got = fetch_url(str(args["url"]))
        page = extract(got["body"], got.get("content_type", ""), got["url"])
        return {"url": got["url"], "final_url": got["final_url"],
                "status": got["status"], "content_type": got["content_type"],
                "bytes": got["bytes"], "title": page.get("title", ""),
                "text": page.get("text", "")[:20000],
                "words": page.get("words", 0)}
    if tool == "extract_text":
        got = fetch_url(str(args["url"]))
        return extract(got["body"], got.get("content_type", ""), got["url"])
    if tool == "download_asset":
        return store.download_asset(str(args["url"]),
                                    licence=args.get("licence"),
                                    creator=args.get("creator"),
                                    purpose=str(args.get("purpose") or ""))
    if tool == "fetch_rss":
        return {"results": fetch_rss(str(args["url"]),
                                     limit=int(args.get("limit") or 10))}
    if tool in {"research_brief", "share_research"}:
        scout = ResearchScout(store=store)
        brief = scout.research(str(args["topic"]),
                               download_assets=bool(args.get("download_assets")))
        out: dict[str, Any] = {"brief": brief}
        if tool == "share_research":
            if channel is None:
                from content_platform.agent_channel.channel import AgentChannel
                channel = AgentChannel(
                    Path(args.get("channel_path")
                         or "data/agent_channel/channel.jsonl"))
            out["shared"] = scout.share_to_channel(channel, brief)
        return out
    if tool == "latest_briefs":
        if channel is None:
            from content_platform.agent_channel.channel import AgentChannel
            channel = AgentChannel(
                Path(args.get("channel_path")
                     or "data/agent_channel/channel.jsonl"))
        return {"briefs": latest_briefs(channel,
                                        limit=int(args.get("limit") or 5))}
    return {"error": f"unknown research tool {tool!r}; tools={TOOLS}"}
