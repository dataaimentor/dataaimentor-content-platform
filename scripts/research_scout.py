#!/usr/bin/env python3
"""CLI: research a topic, print/share brief. Free sources only."""
import argparse, json, sys
sys.path.insert(0, "src")
from content_platform.research.scout import ResearchScout

p = argparse.ArgumentParser(); p.add_argument("topic")
p.add_argument("--download", action="store_true"); p.add_argument("--share", action="store_true")
a = p.parse_args()
scout = ResearchScout()
brief = scout.research(a.topic, download_assets=a.download)
if a.share:
    from content_platform.agent_channel.channel import AgentChannel
    scout.share_to_channel(AgentChannel(), brief)
print(json.dumps(brief, indent=2)[:8000])
