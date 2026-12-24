#!/usr/bin/env python3
"""Rewrite every department playbook's "Latest numbers" from analytics.

Runs after the analytics ingest. Numbers only from analytics_history.json
(Meta Graph) and the competitor snapshot; nothing estimated.
"""
from __future__ import annotations

import datetime as dt
import json
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from content_platform import playbooks  # noqa: E402
from content_platform.guides_lesson import live_wiring as lw  # noqa: E402


def _med(rows, key):
    vals = [r.get(key) for r in rows if isinstance(r.get(key), (int, float))]
    return round(st.median(vals), 1) if vals else None


def summary(root: Path = ROOT) -> dict:
    recs = [r for r in lw.load_analytics_records(root) if not r.get("insights_error")]
    recs.sort(key=lambda r: r.get("timestamp") or "")
    last7 = recs[-14:]
    best = sorted(recs[-30:], key=lambda r: (r.get("avg_watch_ms") or 0), reverse=True)[:3]
    choice = lw.analytics_choice(recs, root)
    return {
        "date": dt.date.today().isoformat(), "reels": len(recs),
        "recent": {"median_views": _med(last7, "views"), "median_skip": _med(last7, "skip_rate"),
                   "median_watch_s": round((_med(last7, "avg_watch_ms") or 0) / 1000, 1),
                   "saves": sum(int(r.get("saves") or 0) for r in last7),
                   "comments": sum(int(r.get("comments") or 0) for r in last7)},
        "best": [{"hook": r.get("hook_pattern"), "watch_s": round((r.get("avg_watch_ms") or 0) / 1000, 1),
                  "views": r.get("views"), "link": r.get("permalink")} for r in best],
        "hook_pattern": choice.get("hook_pattern"), "hook_source": choice.get("hook_source"),
        "killed": choice.get("killed_hook_patterns") or [],
    }


def render(s: dict, department: str) -> str:
    r = s["recent"]
    lines = [f"Updated {s['date']} from {s['reels']} measured reels (medians over the last 14).",
             f"- Median views {r['median_views']}, skip rate {r['median_skip']}%, "
             f"average watch {r['median_watch_s']} s; {r['saves']} saves and {r['comments']} comments in total.",
             f"- Next hook pattern: {s['hook_pattern']} (from {s['hook_source']})."]
    if s["killed"]:
        lines.append(f"- Killed patterns (3 weak reels in a row): {', '.join(s['killed'])}.")
    if department in ("content", "analytics", "research") and s["best"]:
        lines.append("- Longest-watched recent reels: " + "; ".join(
            f"{b['hook']} {b['watch_s']} s ({b['views']} views) {b['link']}" for b in s["best"]))
    return "\n".join(lines)


def our_followers() -> int:
    """followers_count from the Graph API; OWN_FOLLOWERS overrides; 0 if unknown."""
    import os
    if os.getenv("OWN_FOLLOWERS", "").isdigit():
        return int(os.environ["OWN_FOLLOWERS"])
    token, ig = os.getenv("META_ACCESS_TOKEN", ""), os.getenv("META_IG_USER_ID", "")
    if not (token and ig):
        return 0
    try:
        from content_platform.crosspost.graph import request
        return int(request("GET", f"https://graph.facebook.com/v27.0/{ig}?fields=followers_count"
                                  f"&access_token={token}", timeout=20).get("followers_count") or 0)
    except Exception:  # noqa: BLE001
        return 0


def main() -> int:
    from content_platform.community import collab_targets
    s = summary()
    changed = [d for d in playbooks.departments()["departments"]
               if playbooks.write_numbers(d, render(s, d))]
    if collab_targets.write(ROOT, our_followers(), s["date"]):
        changed.append("distribution/COLLABS.md")
    print(json.dumps({"changed": changed, "summary": s}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
