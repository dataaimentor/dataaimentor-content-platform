"""Daily "AI businesses you can start" series for @dataaimentor (owner ask, 2 Jan 2027).

One post a day: an Explore-style cover (one huge number, the year, a short bold
promise, one strong 3D object, a highlighted word), one slide per idea, a CTA
slide, a Kokoro-voiced reel made from those slides, and a free PDF that the
existing comment poller DMs to anyone who comments the post's keyword.

- research: which tools are real and reachable today (seed list in
  config/ai_playbook.json, every site re-checked each run) plus tools launched
  in the last few days (Hacker News Show HN, GitHub), so each post names
  tools people are using now.
- writer: the model writes the ideas from that checked list only. A tool that is
  not on the list, an income promise, a price or a made-up date fails the run;
  a missed day beats a post with a false claim.
- render / reel / guide: slides, reel and PDF. Covers and slides rotate layout,
  palette, fonts and 3D object; data/ai_playbook/history.json keeps the last
  combinations and every angle, keyword and tool set used, so nothing repeats.

The owner turned the schedule on (2 Jan 2027). Setting the repository variable
AI_PLAYBOOK_LIVE=false pauses it. Manual runs build only unless "publish" is ticked.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = REPO_ROOT / "config" / "ai_playbook.json"
HISTORY_PATH = REPO_ROOT / "data" / "ai_playbook" / "history.json"
