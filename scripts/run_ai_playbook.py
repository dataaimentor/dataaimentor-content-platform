#!/usr/bin/env python3
"""Daily "AI businesses you can start" post for @dataaimentor.

  build    research today's tools, write the post, render slides + reel + PDF,
           register the comment keyword. Writes output/storage/ai_playbook/<date>/.
  publish  post the built reel, or with --format carousel the every-other-day
           carousel (its own angle, keyword and PDF), through the Meta Graph API. Needs
           AUTO_PUBLISH=true; the workflow skips it when AI_PLAYBOOK_LIVE=false.

The workflow commits between the two steps so the media and PDF have public
raw.githubusercontent.com URLs before Instagram fetches them.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.ai_playbook import REPO_ROOT  # noqa: E402
from content_platform.ai_playbook import guide, render, research, writer  # noqa: E402
from content_platform.lead_magnet import per_reel  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
OUT_ROOT = REPO_ROOT / "output" / "storage" / "ai_playbook"
RAW = "https://raw.githubusercontent.com/dataaimentor/dataaimentor-content-platform/main"


def warn(msg: str) -> None:
    print(f"::warning::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"WARNING: {msg}", flush=True)


def folder(day: date, fmt: str) -> str:
    """The daily reel keeps the plain date; the every-other-day carousel gets its own post."""
    return day.isoformat() + ("-carousel" if fmt == "carousel" else "")


def build(day: date, fmt: str = "reel", skip_reel: bool = False) -> dict:
    slot = folder(day, fmt)
    out = OUT_ROOT / slot
    seed = "carousel" if fmt == "carousel" else ""
    skip_reel = skip_reel or fmt == "carousel"
    manifest_path = out / "manifest.json"
    if manifest_path.exists():
        print(f"Already built for {day}: {manifest_path}")
        return json.loads(manifest_path.read_text())
    hist = writer.load_history()
    tools = research.todays_tools()
    fresh = [t for t in tools if t.get("fresh")]
    print(f"{len(tools)} tools checked today ({len(fresh)} new launches)")
    if len(tools) < 12:
        raise SystemExit(f"Only {len(tools)} tool sites answered; skipping today rather than guess.")
    post = writer.write_post(day, tools, hist, seed=seed)
    look = render.pick_look(slot + post["keyword"], hist.get("looks", []))
    art = render.render_all(post, look, out / "slides")
    for p in art["problems"]:
        warn(p)
    pdf_path = per_reel.PDF_DIR / f"reel-{post['keyword'].lower()}.pdf"
    g = guide.build_guide(post, pdf_path)
    content_id = f"aibiz-{slot}"
    reg = guide.register(post, g, content_id)
    reel_info = None
    if not skip_reel:
        from content_platform.ai_playbook import reel
        jpgs = [s["jpg"] for s in art["slides"]]
        reel_info = reel.build_reel(post, look, jpgs, art["reel_cover"], out / "reel.mp4", Path("/tmp/aibiz-reel"))
        reel_info["path"] = str(reel_info["path"])
    cap = writer.caption(post, carousel=fmt == "carousel")
    (out / "caption.txt").write_text(cap, encoding="utf-8")
    rel = lambda p: str(Path(p).resolve().relative_to(REPO_ROOT))  # noqa: E731
    manifest = {
        "date": day.isoformat(), "slot": fmt, "content_id": content_id, "keyword": post["keyword"], "angle": post["angle"],
        "look": look.key, "caption": cap, "post": post,
        "slides": [rel(s["jpg"]) for s in art["slides"]], "reel_cover": rel(art["reel_cover"]),
        "reel": rel(reel_info["path"]) if reel_info else None, "reel_seconds": reel_info and reel_info["seconds"],
        "pdf": rel(pdf_path), "pdf_url": reg["url"], "pdf_pages": g["pages"],
        "layout_warnings": art["problems"], "published": None,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    hist.setdefault("posts", []).append({
        "date": day.isoformat(), "slot": fmt, "content_id": content_id, "angle": post["angle"], "keyword": post["keyword"],
        "ideas": [i["name"] for i in post["ideas"]], "tools": [t["name"] for t in post["tools_used"]],
        "look": look.key, "published": None})
    hist.setdefault("looks", []).append(look.key)
    writer.save_history(hist)
    print(json.dumps({k: manifest[k] for k in ("date", "keyword", "angle", "look", "reel", "pdf", "pdf_pages")}, indent=2))
    return manifest


def publish(day: date, fmt: str) -> dict:
    from content_platform.publishing.meta_adapter import MetaPublishingAdapter
    if os.environ.get("AUTO_PUBLISH", "").lower() != "true":
        raise SystemExit("Refusing to publish: AUTO_PUBLISH must be true.")
    mpath = OUT_ROOT / folder(day, fmt) / "manifest.json"
    m = json.loads(mpath.read_text())
    if m.get("published"):
        print(f"Already published: {m['published']}")
        return m
    if not per_reel.registry_entry_for(m["keyword"]):
        raise SystemExit(f"Keyword {m['keyword']} is not registered; the DM would have no PDF.")
    meta = MetaPublishingAdapter()
    if fmt == "carousel":
        res = meta.publish_carousel([f"{RAW}/{s}" for s in m["slides"][:10]], m["caption"])
    else:
        if not m.get("reel"):
            raise SystemExit("No reel was built for this day.")
        res = meta.publish_reel(f"{RAW}/{m['reel']}", m["caption"], cover_url=f"{RAW}/{m['reel_cover']}")
    m["published"] = {"format": fmt, **{k: res.get(k) for k in ("instagram_media_id", "permalink", "published_at")}}
    mpath.write_text(json.dumps(m, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    hist = writer.load_history()
    for p in hist.get("posts", []):
        if p.get("content_id", "aibiz-" + p["date"]) == m["content_id"]:
            p["published"] = m["published"]
    writer.save_history(hist)
    print(json.dumps(m["published"], indent=2))
    return m


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["build", "publish"])
    ap.add_argument("--date", default="", help="YYYY-MM-DD (default: today in IST)")
    ap.add_argument("--format", default=os.environ.get("AI_PLAYBOOK_FORMAT", "reel"), choices=["reel", "carousel"])
    ap.add_argument("--skip-reel", action="store_true")
    a = ap.parse_args()
    day = date.fromisoformat(a.date) if a.date else datetime.now(IST).date()
    if (a.format == "carousel" and os.environ.get("SCHEDULED") == "true"
            and not research.load_config().get("carousel_live")):
        print("Carousel slot is off (carousel_live is false in config/ai_playbook.json); nothing to do.")
        return
    try:
        if a.step == "build":
            build(day, a.format, skip_reel=a.skip_reel)
        else:
            publish(day, a.format)
    except writer.PostError as exc:
        warn(f"Skipping today's AI businesses post: {exc}")
        sys.exit(3)


if __name__ == "__main__":
    main()
