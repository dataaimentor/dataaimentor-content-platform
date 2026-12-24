"""Collab and big-account target list (25 Dec 2026), written to
playbooks/distribution/COLLABS.md from the competitor snapshot.

A collab works when both sides post and promote, the partner is
complementary (teaches a neighbouring topic, not the same one) and close in
size. So accounts are put in three rungs by size against ours:
- peer: up to 5x our followers, realistic to pitch now;
- next rung: up to 50x, pitch once we have one breakout reel to show;
- learn from: bigger, study their hooks, don't pitch.
Within a rung, higher engagement first. Private notes only: owner rule (25 Dec 2026) is that no other account is
tagged, mentioned or contacted unless he names it. Nothing is sent from here.
"""
from __future__ import annotations

import json
from pathlib import Path

NEIGHBOUR_HINTS = ("web", "frontend", "github", "tech", "ai", "skills", "decod")


def rank(snapshot: dict, our_followers: int) -> dict[str, list[dict]]:
    ours = max(int(our_followers or 0), 50)
    rungs: dict[str, list[dict]] = {"peer": [], "next": [], "learn": []}
    for a in snapshot.get("analyses", []):
        f = int(a.get("followers") or 0)
        if not f:
            continue
        rung = "peer" if f <= 5 * ours else "next" if f <= 50 * ours else "learn"
        rungs[rung].append({
            "username": a["username"], "followers": f,
            "engagement": a.get("engagement_rate_pct") or 0,
            "median_views": a.get("median_views"),
            "keyword_cta": a.get("keyword_cta_rate"),
            "neighbour": any(h in a["username"].lower() for h in NEIGHBOUR_HINTS),
        })
    for v in rungs.values():
        v.sort(key=lambda x: (-x["engagement"], -x["followers"]))
    return rungs


def render(rungs: dict[str, list[dict]], our_followers: int, date: str) -> str:
    head = {"peer": "Pitch now (up to 5x our size)",
            "next": "Pitch after a breakout reel (up to 50x)",
            "learn": "Learn from, don't pitch"}
    out = [f"Updated {date} from the competitor snapshot; we have about {our_followers} followers.", ""]
    for k in ("peer", "next", "learn"):
        out.append(f"**{head[k]}**")
        if not rungs[k]:
            out.append("- none in the watchlist yet")
        for a in rungs[k][:8]:
            mv = f", median views {int(a['median_views'])}" if a.get("median_views") else ""
            out.append(f"- @{a['username']}: {a['followers']:,} followers, engagement "
                       f"{a['engagement']}%{mv}")
        out.append("")
    return "\n".join(out).strip()


def write(root: Path, our_followers: int, date: str) -> bool:
    snap = root / "data/competitor_intel/latest.json"
    if not snap.exists():
        return False
    body = render(rank(json.loads(snap.read_text()), our_followers), our_followers, date)
    p = root / "playbooks/distribution/COLLABS.md"
    start, end = "<!-- collab-targets:start -->", "<!-- collab-targets:end -->"
    text = p.read_text() if p.exists() else ""
    import re
    block = f"{start}\n{body}\n{end}"
    new = (re.sub(re.escape(start) + ".*?" + re.escape(end), block, text, flags=re.S)
           if start in text else text.rstrip() + "\n\n" + block + "\n")
    if new != text:
        p.write_text(new)
        return True
    return False
