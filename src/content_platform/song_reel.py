"""Song Reel mode: explain one Data+AI topic as a song, 1/day at 17:00 IST.

Pattern learned from @lj.techie MCP item song (663k plays, checked
2026-12-19): persona hook in line 1, one concept per verse, repeating
chorus naming the topic, caption carrying full notes + save/comment ask.
Pattern only — original English lyrics, no copied wording/style. Owner
asked folk/DJ/energetic, rotating genres daily.

Free/open-source only: ACE-Step (Apache-2.0, local, lyrics->song) ->
MusicGen/AudioCraft (MIT code, local instrumental) -> procedural
backing track generated in-repo (stdlib) under the free TTS chant.
Never a paid/prepaid music API. Backend used is recorded loudly.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any

# (id, label, bpm, ace-step prompt style, backing pattern)
GENRES: list[dict[str, Any]] = [
    {"id": "folk", "label": "Folk", "bpm": 96,
     "style": "acoustic folk, dholak and harmonium, call and response",
     "pattern": "folk"},
    {"id": "dj", "label": "DJ", "bpm": 128,
     "style": "DJ dance remix, four on the floor, synth drops",
     "pattern": "dj"},
    {"id": "energetic", "label": "Energetic pop", "bpm": 132,
     "style": "high energy pop anthem, claps, driving drums",
     "pattern": "energetic"},
    {"id": "hiphop", "label": "Hip-hop", "bpm": 92,
     "style": "boom bap hip hop, punchy kick and snare",
     "pattern": "hiphop"},
    {"id": "rock", "label": "Rock", "bpm": 140,
     "style": "garage rock, electric guitar riff, live drums",
     "pattern": "rock"},
    {"id": "lofi", "label": "Lo-fi", "bpm": 78,
     "style": "lo-fi chill beats, vinyl crackle, mellow keys",
     "pattern": "lofi"},
    {"id": "classical_fusion", "label": "Classical fusion", "bpm": 104,
     "style": "Indian classical fusion, tabla, sitar, strings",
     "pattern": "folk"},
]

SONG_SLOT_IST = "17:00"  # 2.5h clear of guides 14:30 and 19:30, 9h after 08:00


def genre_for_date(day: _dt.date | None = None) -> dict[str, Any]:
    day = day or _dt.date.today()
    return GENRES[day.toordinal() % len(GENRES)]


def _clean(text: Any, limit: int = 90) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip(" .")
    return text[:limit].rstrip(" ,;")


def _concepts(brief: dict[str, Any], strategy: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for key in ("key_points", "concepts", "takeaways", "learning_objectives"):
        val = brief.get(key) or strategy.get(key)
        if isinstance(val, list):
            out += [_clean(v) for v in val if _clean(v)]
    for key in ("core_idea", "summary", "learning_objective", "hook"):
        if _clean(brief.get(key) or strategy.get(key)):
            out.append(_clean(brief.get(key) or strategy.get(key)))
    seen, uniq = set(), []
    for c in out:
        if c.lower() not in seen:
            seen.add(c.lower()); uniq.append(c)
    return uniq[:5]


def build_lyrics(topic: str, brief: dict[str, Any], strategy: dict[str, Any],
                 keyword: str, genre: dict[str, Any]) -> dict[str, Any]:
    """Chorus hook (keyword in first 3s) -> verse per concept -> chorus -> CTA outro."""
    topic = _clean(topic, 60) or "Data and AI"
    hook = _clean(strategy.get("hook"), 70) or f"Stop getting {topic} wrong"
    chorus = [
        f"{hook}, comment {keyword} for the free PDF!",
        f"{topic}, sing it once and it stays in your head,",
        f"{topic}, every pipeline, every thread,",
        f"Follow Data AI Mentor, learn it like a song instead!",
    ]
    verses = []
    for i, concept in enumerate(_concepts(brief, strategy) or
                                 [f"{topic} solves a real production pain"], 1):
        verses.append(f"Verse {i}: {concept}, that's the line to remember,")
    outro = [
        f"Like it, share it, comment {keyword} for the free PDF,",
        "Follow @dataaimentor, tomorrow a brand new song for you!",
    ]
    lines = chorus[:2] + verses + chorus[2:] + outro
    return {"chorus": chorus, "verses": verses, "outro": outro, "lines": lines,
            "ace_step_lyrics": "[chorus]\n" + "\n".join(chorus) +
            "\n[verse]\n" + "\n".join(verses) + "\n[outro]\n" + "\n".join(outro)}


def sanitize_scene_bodies(spec: dict[str, Any],
                          topic: str = "") -> list[str]:
    """Fill empty/short scene bodies so schema validation (body
    minLength 5) never kills the loop. Deterministic loop-back repair:
    body <- narration/caption/headline/topic, never duplicating the
    headline (strict visual QA overlap rule). Returns repairs made."""
    repairs: list[str] = []
    topic = _clean(topic or spec.get("topic"), 60) or "Data and AI"
    for i, scene in enumerate(spec.get("scenes") or []):
        if not isinstance(scene, dict):
            continue
        body = _clean(scene.get("body"), 220)
        if len(body) >= 5:
            scene["body"] = body
            continue
        headline = _clean(scene.get("headline"), 90)
        fill = ""
        for cand in (scene.get("narration"), scene.get("caption"),
                     scene.get("before"), scene.get("after")):
            cand = _clean(cand, 220)
            if len(cand) >= 5 and cand.lower()[:24] not in headline.lower() \
                    and headline.lower()[:24] not in cand.lower():
                fill = cand
                break
        if not fill:
            fill = f"{topic}, explained step by step."
        scene["body"] = fill
        repairs.append(f"scene {i + 1} body filled")
    return repairs


def apply_song_mode(spec: dict[str, Any], brief: dict[str, Any],
                    strategy: dict[str, Any], keyword: str,
                    day: _dt.date | None = None) -> dict[str, Any]:
    genre = genre_for_date(day)
    lyrics = build_lyrics(str(brief.get("topic") or spec.get("topic") or ""),
                          brief, strategy, keyword, genre)
    scenes = spec.get("scenes") or []
    lines = lyrics["lines"]
    for i, scene in enumerate(scenes):
        line = lines[min(i, len(lines) - 1)] if lines else scene.get("narration", "")
        scene["narration"] = line
        scene["caption"] = line
        scene["song_line"] = True
    spec["voiceover_script"] = " ".join(lines)
    spec["song"] = {
        "mode": "song_reel", "slot_ist": SONG_SLOT_IST, "genre": genre,
        "lyrics": lyrics, "keyword": keyword,
        "backend_chain": ["ace-step-local", "musicgen-audiocraft-local",
                          "procedural-backing+free-tts-chant"],
        "paid_models": False,
        "reference_pattern": "persona hook, verse-per-concept, chorus, notes caption",
    }
    spec["format"] = "song_reel"
    repairs = sanitize_scene_bodies(
        spec, str(brief.get("topic") or spec.get("topic") or ""))
    if repairs:
        spec["song"]["scene_body_repairs"] = repairs
    return spec


def validate_song_spec(spec: dict[str, Any]) -> list[str]:
    """QA loop gate: catastrophic only, everything else warn-not-block."""
    problems = []
    song = spec.get("song") or {}
    if not song:
        return ["song metadata missing"]
    lines = (song.get("lyrics") or {}).get("lines") or []
    if len(lines) < 5:
        problems.append("lyrics too short")
    kw = str(song.get("keyword") or "")
    if kw and kw not in (lines[0] if lines else ""):
        problems.append("keyword not in first lyric line (first 3s)")
    if song.get("paid_models"):
        problems.append("paid music model forbidden")
    if not spec.get("scenes"):
        problems.append("no scenes")
    for i, scene in enumerate(spec.get("scenes") or []):
        if isinstance(scene, dict) and len(
                str(scene.get("body") or "").strip()) < 5:
            problems.append(f"scene {i + 1} body empty/short")
    return problems
