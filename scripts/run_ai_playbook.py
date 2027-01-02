#!/usr/bin/env python3
"""Daily "AI businesses you can start" post for @dataaimentor.

  build    research today's tools, write the post, render slides + reel + PDF,
           register the comment keyword. Writes output/storage/ai_playbook/<date>/.
  publish  post the built reel (or carousel) through the Meta Graph API. Needs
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


def build(day: date, skip_reel: bool = False) -> dict:
    out = OUT_ROOT / day.isoformat()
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
    post = writer.write_post(day, tools, hist)
    look = render.pick_look(day.isoformat() + post["keyword"], hist.get("looks", []))
    art = render.render_all(post, look, out / "slides")
    for p in art["problems"]:
        warn(p)
    pdf_path = per_reel.PDF_DIR / f"reel-{post['keyword'].lower()}.pdf"
    g = guide.build_guide(post, pdf_path)
    content_id = f"aibiz-{day.isoformat()}"
    reg = guide.register(post, g, content_id)
    reel_info = None
    if not skip_reel:
        from content_platform.ai_playbook import reel
        jpgs = [s["jpg"] for s in art["slides"]]
        reel_info = reel.build_reel(post, look, jpgs, art["reel_cover"], out / "reel.mp4", Path("/tmp/aibiz-reel"))
        reel_info["path"] = str(reel_info["path"])
    cap = writer.caption(post)
    (out / "caption.txt").write_text(cap, encoding="utf-8")
    rel = lambda p: str(Path(p).resolve().relative_to(REPO_ROOT))  # noqa: E731
    manifest = {
        "date": day.isoformat(), "content_id": content_id, "keyword": post["keyword"], "angle": post["angle"],
        "look": look.key, "caption": cap, "post": post,
        "slides": [rel(s["jpg"]) for s in art["slides"]], "reel_cover": rel(art["reel_cover"]),
        "reel": rel(reel_info["path"]) if reel_info else None, "reel_seconds": reel_info and reel_info["seconds"],
        "pdf": rel(pdf_path), "pdf_url": reg["url"], "pdf_pages": g["pages"],
        "layout_warnings": art["problems"], "published": None,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    hist.setdefault("posts", []).append({
        "date": day.isoformat(), "angle": post["angle"], "keyword": post["keyword"],
        "ideas": [i["name"] for i in post["ideas"]], "tools": [t["name"] for t in post["tools_used"]],
        "look": look.key, "published": None})
    hist.setdefault("looks", []).append(look.key)
    writer.save_history(hist)
    print(json.dumps({k: manifest[k] for k in ("date", "keyword", "angle", "look", "reel", "pdf", "pdf_pages")}, indent=2))
    return manifest


def pick_manifest(day: date, fmt: str) -> Path | None:
    """Today's post if it is built and not yet posted, else the earliest stock post
    (built ahead for a later date) that is not posted and suits the format."""
    todays = OUT_ROOT / day.isoformat() / "manifest.json"
    candidates = [todays] + sorted(p for p in OUT_ROOT.glob("*/manifest.json") if p.parent.name > day.isoformat())
    for mp in candidates:
        if not mp.exists():
            continue
        m = json.loads(mp.read_text())
        if m.get("published"):
            continue
        if fmt == "reel" and not m.get("reel"):
            continue
        if mp != todays:
            warn(f"Today's post is missing or already out; posting stock post {mp.parent.name} instead")
        return mp
    return None


def stock(day: date, ahead: int, most: int) -> int:
    """Build posts for the coming days so a day never goes empty."""
    made = 0
    for i in range(1, ahead + 1):
        if made >= most:
            break
        d = day + timedelta(days=i)
        if (OUT_ROOT / d.isoformat() / "manifest.json").exists():
            continue
        try:
            build(d)
            made += 1
        except (SystemExit, writer.PostError, Exception) as exc:  # one bad day must not stop the rest
            warn(f"Stock build for {d} failed: {exc}")
    ready = sum(1 for p in OUT_ROOT.glob("*/manifest.json")
                if p.parent.name > day.isoformat() and not json.loads(p.read_text()).get("published"))
    print(f"Built {made} stock posts; {ready} ready for later days")
    return made


def publish(day: date, fmt: str) -> dict:
    from content_platform.publishing.meta_adapter import MetaPublishingAdapter
    if os.environ.get("AUTO_PUBLISH", "").lower() != "true":
        raise SystemExit("Refusing to publish: AUTO_PUBLISH must be true.")
    mpath = pick_manifest(day, fmt)
    if mpath is None:
        raise writer.PostError("nothing built for today and no stock post left")
    m = json.loads(mpath.read_text())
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
        if p["date"] == m["date"]:
            p["published"] = m["published"]
    writer.save_history(hist)
    print(json.dumps(m["published"], indent=2))
    return m


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["build", "publish", "stock"])
    ap.add_argument("--ahead", type=int, default=14, help="stock: days ahead to keep built")
    ap.add_argument("--most", type=int, default=3, help="stock: most posts to build this run")
    ap.add_argument("--date", default="", help="YYYY-MM-DD (default: today in IST)")
    ap.add_argument("--format", default=os.environ.get("AI_PLAYBOOK_FORMAT", "reel"), choices=["reel", "carousel"])
    ap.add_argument("--skip-reel", action="store_true")
    a = ap.parse_args()
    day = date.fromisoformat(a.date) if a.date else datetime.now(IST).date()
    try:
        if a.step == "build":
            build(day, skip_reel=a.skip_reel or a.format == "carousel")
        elif a.step == "stock":
            stock(day, a.ahead, a.most)
        else:
            publish(day, a.format)
    except writer.PostError as exc:
        warn(f"Skipping today's AI businesses post: {exc}")
        sys.exit(3)


if __name__ == "__main__":
    main()
