"""The post's free starter guide PDF, DMed by the comment poller.

Built with the repo's premium PDF studio, so it gets a fresh design, a cover
with the small logo and a last page with the logo, clickable @dataaimentor and
@dataainews links and a follow line (owner rule, checked by brand_problems)."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from content_platform.lead_magnet import per_reel


def sections(post: dict[str, Any]) -> list[tuple[str, list[str]]]:
    n = post["n"]
    secs: list[tuple[str, list[str]]] = [(
        "Do this today",
        [f"{n} AI businesses you can start in {post['year']}, each with the exact tools to use.",
         "Pick one idea, not all of them. Give it one honest week using the plan at the end.",
         "No idea here is a promise of income. Each one is a skill people already pay for, "
         "done faster with today's AI tools.",
         "- [ ] Read all ideas once",
         "- [ ] Pick the one closest to what you already know",
         "- [ ] Block one hour a day for the next 7 days"],
    )]
    tools = {t["name"]: t for t in post["tools_used"]}
    for i, idea in enumerate(post["ideas"], 1):
        lines = [idea["tag"], f"Who pays: {idea['who']}"]
        lines += [f"- [ ] {s}" for s in idea["steps"]]
        lines += ["Tool | What you use it for | Site"]
        for name in idea["tools"]:
            t = tools.get(name, {})
            what = t.get("what") or ", ".join(t.get("tags", [])[:2])
            lines.append(f"{name} | {what} | {t.get('domain', '')}")
        lines.append(f"Watch out: {idea['watch']}")
        secs.append((idea["name"], lines))
    secs.append(("Your first week", [f"- [ ] Day {k}: {s}" for k, s in enumerate(post["guide_week"][:7], 1)]))
    secs.append(("Your first message to a client",
                 [post["first_message"], "Send it to five people, not fifty. Change one line for each person.",
                  "Prove it: note who replied and what they asked. That is your next version."]))
    checked = post["tools_used"][0].get("checked_on", date.today().isoformat()) if post["tools_used"] else ""
    secs.append(("Tools in this guide",
                 [f"Every tool below was checked on its own website on {checked}. Features and free plans "
                  "change, so check the site before you rely on one.",
                  "Tool | Used for | Site"]
                 + [f"{t['name']} | {t.get('what') or ', '.join(t.get('tags', [])[:2])} | {t['domain']}"
                    for t in post["tools_used"]]))
    return secs


def build_guide(post: dict[str, Any], out: Path) -> dict[str, Any]:
    title = f"{post['n']} AI Businesses Starter Guide {post['year']}"
    chips = [i["short"] for i in post["ideas"] if len(i["short"]) <= 26]
    chips += [t["name"] for t in post["tools_used"] if t["name"] not in chips]
    chips = chips[:4]
    pdf = per_reel.render_guide_pdf(title, post["keyword"], sections(post), category="AI Business",
                                    chips=chips, promise="A first-week plan, a first message and the exact tools")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(pdf)
    return {"path": out, "title": title, "pages": per_reel.pdf_page_count(pdf)}


def register(post: dict[str, Any], guide: dict[str, Any], content_id: str) -> dict[str, Any]:
    """Register the keyword so the comment poller DMs this post's PDF."""
    entry = {"keyword": post["keyword"], "url": per_reel.pdf_url_for(post["keyword"]),
             "title": guide["title"], "pages": guide["pages"], "content_id": content_id,
             "date": post["date"], "series": "ai_playbook"}
    per_reel.append_registry(entry)
    return entry
