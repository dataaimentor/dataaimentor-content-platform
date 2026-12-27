"""Map content platform lesson and explainer scenes onto guides' scene types.

Guides' template.html builds each scene type from a fixed set of fields
(see BUILD in template.html). Every scene here is mapped to one of those,
with text cut to guides' limits so nothing overflows its box.
"""
from __future__ import annotations

import re
from typing import Any

CTA_RE = re.compile(r"\bcomment\b", re.I)


def _cut(text: Any, n: int) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(t) <= n:
        return t
    cut = t[: n - 1].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut + "…"


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(text or "")) if s.strip()]


def _filename(code: list[str]) -> str:
    joined = "\n".join(code)
    if ">>>" in joined or re.search(r"\b(import|def|print|from)\b", joined):
        return "trap.py"
    return "query.sql"


def cta_line(keyword: str) -> str:
    # 27 Dec 2026 (owner): any comment gets the PDF, so the reel says so.
    return "Comment any word for the free PDF"


def _cover(headline: str, kicker: str, style: str, sticker: str = "") -> dict:
    c = {"style": style, "title": _cut(headline, 46), "kicker": _cut(kicker, 48)}
    if sticker:
        c["sticker"] = _cut(sticker, 28)
    if style == "negative":
        c["stamp"] = "Trap"
    return c


def lesson_scene(s, i: int, keyword: str, series_label: str) -> tuple[str, dict]:
    """One guides scene (type, content) for a content platform lesson Scene."""
    t = s.type
    items = [str(x) for x in (s.items or []) if str(x).strip()]
    if i == 0 or t == "hook":
        kicker = items[0] if items else series_label
        sticker = items[1] if len(items) > 1 else ""
        return "cover", _cover(s.headline, kicker, "negative", sticker)
    if t in ("code", "terminal") and s.code:
        if t == "terminal":
            return "terminal", {"headline": _cut(s.headline, 48), "command": _cut(s.code[0], 60),
                                "output": [_cut(x, 40) for x in s.code[1:5]] or ["done"],
                                **({"note": _cut(s.body, 70)} if s.body else {})}
        return "code", {"headline": _cut(s.headline, 48), "filename": _filename(s.code),
                        "lines": [str(x)[:44] for x in s.code[:10]],
                        **({"note": _cut(s.body, 70)} if s.body else {})}
    if t == "stat" and s.stat:
        c = {"value": _cut(s.stat, 9), "label": _cut(s.stat_label or s.headline, 40)}
        if s.stat_label and s.headline:
            c["sub"] = _cut(s.headline, 80)
        return "stat", c
    if t == "flow" and len(items) >= 2:
        return "flow", {"headline": _cut(s.headline, 48), "nodes": [_cut(x, 22) for x in items[:5]],
                        **({"note": _cut(s.body, 70)} if s.body else {})}
    if t == "compare" and len(items) >= 2:
        pairs = [re.split(r"\s+(?:\||vs\.?|→|->)\s+", x, maxsplit=1) for x in items]
        if all(len(p) == 2 for p in pairs):
            return "compare", {"headline": _cut(s.headline, 48), "left_label": "Most people",
                               "right_label": "Actually", "rows": [[_cut(a, 30), _cut(b, 30)] for a, b in pairs[:4]]}
        return "points", {"headline": _cut(s.headline, 48), "items": [_cut(x, 64) for x in items[:4]]}
    if t == "scenario":
        parts = items[:3] if len(items) >= 3 else (_sentences(s.body) + ["", "", ""])[:3]
        return "scenario", {"label": "Real scenario", "headline": _cut(s.headline, 56),
                            "problem": _cut(parts[0], 90), "cause": _cut(parts[1], 90), "fix": _cut(parts[2], 90)}
    if t == "recap":
        keep = [x for x in items if not CTA_RE.search(x)] or _sentences(s.narration)[:2]
        cta = cta_line(keyword)
        return "recap", {"headline": _cut(s.headline, 40), "items": [_cut(x, 56) for x in keep[:3]],
                         "cta": _cut(cta, 36)}
    if len(items) >= 2:
        return "points", {"headline": _cut(s.headline, 48), "items": [_cut(x, 64) for x in items[:4]]}
    sub = s.body or (_sentences(s.narration)[1] if len(_sentences(s.narration)) > 1 else "")
    return "hook", {"headline": _cut(s.headline, 42), **({"sub": _cut(sub, 60)} if sub else {})}


def explainer_scene(s, i: int, keyword: str) -> tuple[str, dict]:
    """One guides scene for an everyday-picture explainer scene."""
    v = getattr(s, "visual", {}) or {}
    k = s.type
    if i == 0 or k == "question":
        return "cover", _cover(s.headline, "Explained simply", "question")
    if k == "flow" and len(v.get("stations") or []) >= 2:
        return "flow", {"headline": _cut(s.headline, 48), "nodes": [_cut(x, 22) for x in v["stations"][:5]]}
    if k == "versus" and v.get("left") and v.get("right"):
        lt, rt = v["left"], v["right"]
        return "compare", {"headline": _cut(s.headline, 48), "left_label": _cut(lt.get("label"), 22),
                           "right_label": _cut(rt.get("label"), 22),
                           "rows": [[_cut(lt.get("note", ""), 30), _cut(rt.get("note", ""), 30)]]}
    if k == "map" and v.get("pairs"):
        return "compare", {"headline": _cut(s.headline, 48), "left_label": "In real life",
                           "right_label": "In data", "rows": [[_cut(p[0], 30), _cut(p[1], 30)] for p in v["pairs"][:4]]}
    if k == "stat" and v.get("value"):
        return "stat", {"value": _cut(v["value"], 9), "label": _cut(v.get("label") or s.headline, 40),
                        "sub": _cut(s.headline, 80)}
    if k == "sort" and len(v.get("labels") or []) >= 2:
        items = list(v["labels"][:3]) + ([v["badge"]] if v.get("badge") else [])
        return "points", {"headline": _cut(s.headline, 48), "items": [_cut(x, 64) for x in items[:4]]}
    if k == "recap":
        rule = v.get("rule") or s.narration
        items = _sentences(rule)[:3] or [rule]
        if len(items) == 1 and ", " in items[0]:
            items = [x.strip() for x in items[0].split(", ", 1)]
        return "recap", {"headline": _cut(s.headline, 40), "items": [_cut(x, 56) for x in items[:3]],
                         "cta": cta_line(keyword)}
    kicker = v.get("badge") or ""
    sub = v.get("note") or (_sentences(s.narration)[-1] if s.narration else "")
    if kicker:
        return "title", {"kicker": _cut(kicker, 40), "headline": _cut(s.headline, 60), "sub": _cut(sub, 80)}
    return "hook", {"headline": _cut(s.headline, 42), "sub": _cut(sub, 60)}


def to_guides(lesson, explainer: bool = False) -> list[dict]:
    """All scenes as guides plan scenes: type, content, narration, mascot."""
    keyword = str(getattr(lesson, "keyword", "") or "GUIDE").upper()
    label = series_label(lesson, explainer)
    out = []
    for i, s in enumerate(lesson.scenes):
        typ, content = explainer_scene(s, i, keyword) if explainer else lesson_scene(s, i, keyword, label)
        mascot = "big" if typ == "cover" else "none" if typ in ("code", "terminal") else (
            "corner" if typ in ("recap", "hook", "title") else "none")
        out.append({"type": typ, "content": content, "narration": str(s.narration or ""), "mascot": mascot})
    return out


def series_label(lesson, explainer: bool = False) -> str:
    topic = str(getattr(lesson, "topic", "") or "")
    m = re.match(r"^((?:SQL|Data|Build) Trap #\d+)", topic)
    if m:
        return m.group(1)
    return "Explained simply" if explainer else "Data AI Mentor"
