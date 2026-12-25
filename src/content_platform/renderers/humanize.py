"""Make narration sound like a person explaining (25 Dec 2026).

Owner: "use gaps or human like sounds during explaining". Adds at most three
small touches per reel, always in the same places so it never sounds random:
a short "Okay so," as the explanation starts, a thinking "Hmm..." pause right
before the reveal (the sentence with the numbers), and "See?" before the fix.
Pauses are punctuation, which every voice engine reads as a breath.
"""
from __future__ import annotations

import re

REVEAL = re.compile(r"\d|returned|real total|wrong|instead", re.I)
FIX = re.compile(r"^(use|the fix|fix|write|instead|always|keep)\b", re.I)


def humanize(script: str, max_touches: int = 3) -> str:
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(script or "")) if s.strip()]
    if len(sents) < 4:
        return " ".join(sents)
    touches = 0
    out = []
    done = set()
    for i, s in enumerate(sents):
        if touches < max_touches:
            if i == 2 and "start" not in done:
                s = "Okay so, " + s[0].lower() + s[1:]; done.add("start"); touches += 1
            elif i > 2 and "reveal" not in done and REVEAL.search(s):
                s = "Hmm... " + s; done.add("reveal"); touches += 1
            elif i > 3 and "fix" not in done and FIX.match(s):
                s = "See? " + s; done.add("fix"); touches += 1
        out.append(s)
    return " ".join(out)


def humanize_scene_texts(scenes) -> list[tuple[str, str, str | None]]:
    """[(spoken text, scene type, scene emotion or None)] per scene with the
    same touches as :func:`humanize_scenes`: 'Okay so,' opens the second
    scene, 'Hmm...' opens the reveal (stat) scene, 'See?' opens the fix."""
    out, seen_stat, used = [], False, set()
    for i, sc in enumerate(scenes):
        text = str(getattr(sc, "narration", "") or "").strip()
        kind = getattr(sc, "type", "")
        if not text:
            continue
        if i == 1 and "start" not in used and kind != "stat":
            text = "Okay so, " + text[0].lower() + text[1:]; used.add("start")
        elif kind == "stat" and "reveal" not in used:
            text = "Hmm... " + text; used.add("reveal"); seen_stat = True
        elif seen_stat and kind in ("code", "terminal", "points") and "fix" not in used:
            text = "See? " + text; used.add("fix")
        emo = getattr(sc, "emotion", None)
        out.append((text, kind, emo if isinstance(emo, str) else None))
    return out


def humanize_scenes(scenes) -> str:
    """Scene-aware version used by the reel (see humanize_scene_texts)."""
    return " ".join(t for t, _, _ in humanize_scene_texts(scenes))
