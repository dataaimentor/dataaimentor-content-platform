"""ResearchScout agent: internet research shared to all other agents.

Scout searches free sources, fetches top pages, downloads licence-safe
assets, and posts a cited research brief to the common channel mentioning
script/hook/design agents. Those agents consume briefs from the channel
(``latest_briefs``) so content gets real receipts, fresh stats and
interesting angles — with citations, never invented numbers.
"""
from __future__ import annotations

import re
from typing import Any

from .extract import extract
from .net import fetch_url
from .search import web_search
from .store import ResearchStore

AGENT_ID = "topic_scout"  # existing research-department seat, now internet-powered
CONSUMERS = ["scriptwriter", "hook_agent", "visual_director", "fact_check"]


class ResearchScout:
    def __init__(self, store: ResearchStore | None = None,
                 fetcher=fetch_url, searcher=web_search) -> None:
        self.store = store or ResearchStore()
        self.fetcher = fetcher
        self.searcher = searcher

    def research(self, topic: str, *, limit: int = 8,
                 fetch_top: int = 3, download_assets: bool = False) -> dict[str, Any]:
        cache_key = f"brief:{topic.lower().strip()}"
        cached = self.store.cache_get(cache_key)
        if cached:
            return {**cached, "cached": True}
        found = self.searcher(topic, limit=limit, fetcher=self.fetcher)
        findings, citations = [], []
        for hit in found["results"]:
            citations.append({"title": hit["title"], "url": hit["url"],
                              "source": hit["source"],
                              "credibility": hit["credibility"],
                              "licence": hit.get("licence")})
            if hit["snippet"]:
                findings.append({"claim": hit["snippet"], "url": hit["url"],
                                 "credibility": hit["credibility"]})
        # Deep-read top credible pages for quotable facts/receipts.
        for hit in sorted(found["results"], key=lambda r: -r["credibility"])[:fetch_top]:
            try:
                got = self.fetcher(hit["url"])
                page = extract(got["body"], got.get("content_type", ""), hit["url"])
                for sentence in re.split(r"(?<=[.!?])\s+", page["text"]):
                    if 60 <= len(sentence) <= 280 and re.search(r"\d", sentence):
                        findings.append({"claim": sentence.strip(),
                                         "url": hit["url"],
                                         "credibility": hit["credibility"]})
                        break
            except Exception:
                continue  # one dead page never kills the brief
        assets = []
        if download_assets:
            cc = self.searcher(topic, limit=5, providers=["openverse"],
                               fetcher=self.fetcher)
            for hit in cc["results"]:
                m = re.search(r"asset=(\S+)", hit["snippet"])
                if not m:
                    continue
                try:
                    assets.append(self.store.download_asset(
                        m.group(1), licence=hit.get("licence"),
                        purpose=f"research:{topic}", fetcher=self.fetcher))
                except Exception:
                    continue
        brief = {
            "topic": topic, "agent": AGENT_ID,
            "findings": findings[:12], "citations": citations,
            "assets": assets, "errors": found.get("errors", {}),
            "angles": _angles(topic, findings),
            "cached": False,
        }
        self.store.cache_put(cache_key, brief)
        return brief

    def share_to_channel(self, channel, brief: dict[str, Any]) -> dict[str, Any]:
        lines = [f"Research brief: {brief['topic']} "
                 f"({len(brief['findings'])} findings, "
                 f"{len(brief['citations'])} sources, "
                 f"{len(brief.get('assets', []))} CC assets)"]
        for f in brief["findings"][:5]:
            lines.append(f"- {f['claim'][:200]} [{f['url']}]")
        for a in brief.get("angles", [])[:3]:
            lines.append(f"Angle: {a}")
        lines.append("Consumers: " + " ".join("@" + c for c in CONSUMERS))
        return channel.post_message(
            AGENT_ID, "\n".join(lines), type="message",
            mentions=CONSUMERS,
            meta={"kind": "research_brief", "brief": brief})


def _angles(topic: str, findings: list[dict[str, Any]]) -> list[str]:
    angles = []
    for f in findings:
        nums = re.findall(r"\b\d[\d,.]*\s?(?:%|x|ms|s|GB|MB|million|billion)?\b",
                          f["claim"])
        if nums:
            angles.append(f"Receipt hook for {topic}: lead with {nums[0]} "
                          f"(source {f['url']})")
    if not angles and findings:
        angles.append(f"Contrast hook for {topic}: {findings[0]['claim'][:120]}")
    return angles[:3]


def latest_briefs(channel, limit: int = 5) -> list[dict[str, Any]]:
    """Briefs script/hook/design agents consume from the common channel."""
    briefs = []
    for msg in channel.read_channel(limit=200):
        meta = msg.get("meta") or {}
        if meta.get("kind") == "research_brief" and meta.get("brief"):
            briefs.append(meta["brief"])
    return briefs[-limit:]
