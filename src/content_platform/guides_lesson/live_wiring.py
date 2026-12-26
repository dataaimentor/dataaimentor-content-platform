"""Live pipeline wiring (CEO directive 2026-12-24): poster maker/critic,
research-scout briefs, copyright rectify gate and analytics weights were
built as MCP/standalone tools but never consumed by the live guides-lesson
pipeline. This module is the consumption layer pipeline.py calls:

- analytics_choice: Meta Graph history -> hook_pattern/cover_style weights
  (killed patterns excluded; empty history = loud default, never fake).
- research_match/enrich_brief: latest scout briefs from the common channel
  matched to the topic; cited findings enrich the brief script/hook/design
  consume. No match = recorded, nothing invented.
- choose_poster: poster maker/critic loop picks the actual 1s cover;
  its palette drives content+outro colours (unique per topic, WCAG >=4.5).
- copyright_preflight: rectify loop BEFORE render/publish; never kills
  the reel, unresolved escalates to CEO via channel.
Free/open-source only; guides repo untouched.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

COVER_TO_POSTER = {"negative": "warning", "number": "stat",
                   "question": "question", "warning": "warning",
                   "versus": "versus"}
_STOP = {"the", "a", "an", "in", "of", "for", "to", "with", "and", "your"}


def load_analytics_records(root: Path) -> list[dict]:
    for cand in (root / "data/registry/analytics_history.json",
                 root / "data/analytics_history.json"):
        if cand.exists():
            try:
                return [r for r in json.loads(cand.read_text()).get("records", [])
                        if isinstance(r, dict)]
            except Exception:
                return []
    return []


def _field_weights(records: list[dict], key: str) -> dict[str, float]:
    from .analytics import killed
    dead = killed(records, key)
    agg: dict[str, list[float]] = {}
    for r in records:
        v = r.get(key)
        if not v or v in dead or r.get("insights_error"):
            continue
        views = max(r.get("views") or 1, 1)
        score = ((100 - (r.get("skip_rate") or 90)) / 100
                 + 5 * (r.get("comments") or 0) / views * 100
                 + 3 * (r.get("saves") or 0) / views * 100)
        agg.setdefault(str(v), []).append(score)
    return {k: round(sum(v) / len(v), 4) for k, v in agg.items() if len(v) >= 2}


def analytics_choice(records: list[dict], root: Path | None = None) -> dict[str, Any]:
    """Weights actually consumed: best measured pattern/style wins."""
    from .analytics import killed, pattern_weights
    weights = pattern_weights(records)
    cover_w = _field_weights(records, "cover_style")
    dead_h = sorted(killed(records, "hook_pattern"))
    dead_c = sorted(killed(records, "cover_style"))
    cover = max(cover_w, key=cover_w.get) if cover_w else None
    # 25 Dec 2026: own numbers first, then competitor outliers, then rotation.
    from .hook_bank import choose_pattern
    tested: dict[str, int] = {}
    for r in records:
        if r.get("hook_pattern") and not r.get("insights_error"):
            tested[str(r["hook_pattern"])] = tested.get(str(r["hook_pattern"]), 0) + 1
    picked = choose_pattern(weights, dead_h, root or Path("."),
                            tested_counts=tested)
    hook = picked["pattern"]
    return {
        "records": len(records),
        "hook_pattern": hook, "hook_source": picked["source"],
        "competitor_weights": picked["weights"] if picked["source"] != "own analytics" else {},
        "cover_style": cover,
        "pattern_weights": weights, "cover_weights": cover_w,
        "killed_hook_patterns": dead_h, "killed_cover_styles": dead_c,
        "note": (f"weights from {len(records)} Graph records"
                 if weights or cover_w else
                 "no measured analytics_history yet (ingest pending); "
                 "deterministic defaults, no fake weights"),
    }


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", str(text).lower())
            if w not in _STOP and len(w) > 2}


def research_match(briefs: list[dict], topic: str) -> dict | None:
    want = _tokens(topic)
    best, best_score = None, 0
    for b in briefs or []:
        score = len(want & _tokens(b.get("topic", "")))
        if score > best_score:
            best, best_score = b, score
    return best if best_score >= 1 else None


def enrich_brief(brief: dict, research: dict | None) -> dict[str, Any]:
    """Cited scout findings -> brief fields script/hook/design consume."""
    if not research:
        return {"matched": False, "findings_used": 0, "citations": []}
    findings = [f for f in research.get("findings", []) if f.get("claim")][:3]
    if findings:
        extra = " ".join(str(f["claim"])[:220] for f in findings)
        brief["technical_explanation"] = (
            str(brief.get("technical_explanation") or "") + " " + extra).strip()
    refs = list(brief.get("official_references") or [])
    for c in research.get("citations", [])[:5]:
        if c.get("url") and c["url"] not in refs:
            refs.append(c["url"])
    brief["official_references"] = refs
    brief["research_angles"] = research.get("angles", [])[:3]
    return {"matched": True, "topic": research.get("topic"),
            "findings_used": len(findings),
            "citations": [c.get("url") for c in research.get("citations", [])[:5]],
            "angles": research.get("angles", [])[:3]}


def open_channel(root: Path):
    if os.environ.get("LIVE_WIRING_CHANNEL", "1") == "0":
        return None
    path = root / "data/agent_channel/channel.jsonl"
    if not path.exists():
        return None
    try:
        from content_platform.agent_channel.channel import AgentChannel
        return AgentChannel(path)
    except Exception:
        return None


def channel_briefs(channel) -> list[dict]:
    if channel is None:
        return []
    try:
        from content_platform.research.scout import latest_briefs
        return latest_briefs(channel, limit=20)
    except Exception:
        return []


def choose_poster(lesson, out_path: Path) -> dict[str, Any]:
    """Maker/critic loop; chosen file becomes poster frame + cover.jpg."""
    from content_platform.poster_design.agents import design_poster
    from content_platform.poster_design.tools import suggest_palette
    seed = f"{lesson.topic}|{lesson.keyword}|{lesson.hook}"
    palette = suggest_palette(seed, lesson.topic)
    for i in range(1, 8):  # dark jewel theme: guides look + frame-QA safe
        if palette.get("theme") == "dark":
            break
        palette = suggest_palette(f"{seed}|{i}", lesson.topic)
    report = design_poster(
        {"hook": lesson.hook, "keyword": lesson.keyword,
         "topic": lesson.topic, "seed": seed, "palette": palette,
         "style": COVER_TO_POSTER.get(lesson.cover_style, "warning")},
        out_path)
    best_palette = {**palette,
                    **(report.get("best", {}).get("meta", {}).get("palette")
                       or report.get("best", {}).get("spec", {}).get("palette")
                       or {})}  # keep muted/seed for content scenes
    return {"path": report["path"], "score": report["score"],
            "accepted": report["accepted"],
            "best_revision": report["best_revision"],
            "revisions": report["revision_count"],
            "style": report.get("best", {}).get("style"),
            "palette": best_palette,
            "issues": report.get("best", {}).get("critique", {}).get("issues", [])}


def copyright_preflight(lesson, script: str, caption: str, channel=None,
                        sources: list | None = None) -> dict[str, Any]:
    """Rectify-before-publish gate. Never kills; escalates unresolved."""
    from .qa import copyright_gate
    meta = {
        "script_text": script, "caption": caption,
        "phrase_search": os.environ.get("COPYRIGHT_PHRASE_SEARCH", "1") != "0",
        "sources": [{"url": u, "text": ""} for u in (sources or []) if isinstance(u, str)],
        "assets": [
            {"kind": "image", "path": "cover.jpg", "licence": "PROCEDURAL"},
            {"kind": "audio", "path": "voice.mp3", "licence": "ORIGINAL"},
        ],
        "music": {"licence": "PROCEDURAL"},
        "code_snippets": [{"licence": "OWN", "text": line}
                          for s in lesson.scenes for line in s.code],
    }
    result = copyright_gate(meta, channel=channel, max_rounds=3)
    rectified_script = str(result.get("reel", {}).get("script_text") or script)
    return {"status": result["status"], "rounds": result["rounds"],
            "issues": [i.get("detail") for i in result.get("report", {}).get("issues", [])],
            "history_rounds": len(result.get("history", [])),
            "rectified_script": rectified_script if rectified_script != script else None}


def post_wiring_summary(channel, topic: str, wiring: dict) -> None:
    if channel is None:
        return
    try:
        channel.post_message(
            "analytics_feedback",
            f"Live wiring for {topic!r}: poster maker/critic score="
            f"{wiring.get('poster', {}).get('score')} accepted="
            f"{wiring.get('poster', {}).get('accepted')} palette="
            f"{(wiring.get('poster', {}).get('palette') or {}).get('background')}/"
            f"{(wiring.get('poster', {}).get('palette') or {}).get('accent')}; "
            f"research matched={wiring.get('research', {}).get('matched')} "
            f"findings={wiring.get('research', {}).get('findings_used')}; "
            f"analytics records={wiring.get('analytics', {}).get('records')} "
            f"hook={wiring.get('analytics', {}).get('hook_pattern')} "
            f"cover={wiring.get('analytics', {}).get('cover_style')}; "
            f"copyright={wiring.get('copyright', {}).get('status')}. "
            "No metrics claimed beyond measured records.",
            type="message",
            mentions=["hook_agent", "visual_director", "qa_critic", "topic_scout"],
            meta={"kind": "live_wiring", "topic": topic})
    except Exception:
        pass
