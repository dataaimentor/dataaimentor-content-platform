"""Song Reel mode: explain one Data+AI topic as a song, 1/day at 17:00 IST.

Pattern learned from @lj.techie MCP item song (663k plays, checked
2026-12-19): persona hook in line 1, one concept per verse, repeating
chorus naming the topic, caption carrying full notes + save/comment ask.
Second reference, same creator, Polling vs WebSockets face-off
(150k plays, checked 2026-12-19): interview-scenario hook, two rival
personas trading verses in escalating rounds (polite -> spicy ->
brutal), verdict + rule of thumb, bonus third option, caption as full
round-by-round notes, "which team are you" comment ask. Added as the
qawwali_battle genre + versus_battle format below.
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
    {"id": "qawwali_battle", "label": "Qawwali battle", "bpm": 112,
     "style": "qawwali duel, harmonium, tabla, hand claps, "
              "call and response, two rival singers trading verses",
     "pattern": "qawwali"},
]

# Song formats: standard explainer vs two-persona versus battle.
SONG_FORMATS = ("standard", "versus_battle")
# Escalating round labels for the battle (original wording).
BATTLE_ROUNDS = ("Round 1, polite", "Round 2, reply",
                 "Round 3, spicy", "Final round, brutal")
# Visual language for battle scenes (renderer hints, safe-zone bound:
# centred x64-1016 column, captions 62-72%, nothing in bottom 25%).
BATTLE_VISUALS = {
    "layout": "split-screen two persona cards, centred safe column",
    "badges": ["round badge top-centre", "spice meter per round",
               "running score tally", "verdict stamp",
               "rule-of-thumb card", "team pick end card"],
    "motion": "cards bounce on the beat, loser card shakes on a hit, "
              "winner card glows at the verdict, clap bursts on chorus",
}


def battle_sides(topic: str, brief: dict[str, Any]) -> tuple[str, str] | None:
    """(side_a, side_b) for a comparison topic, else None."""
    for key in ("versus", "comparison", "sides"):
        val = brief.get(key)
        if isinstance(val, (list, tuple)) and len(val) >= 2:
            a, b = _clean(val[0], 40), _clean(val[1], 40)
            if a and b:
                return a, b
    m = re.split(r"\s+(?:vs\.?|versus)\s+", str(topic or ""),
                 flags=re.IGNORECASE)
    if len(m) == 2:
        a, b = _clean(m[0], 40), _clean(m[1], 40)
        if a and b:
            return a, b
    return None


def song_format(topic: str, brief: dict[str, Any],
                genre: dict[str, Any]) -> str:
    """Versus battle for comparison topics and on qawwali day."""
    if battle_sides(topic, brief) or genre.get("id") == "qawwali_battle":
        return "versus_battle"
    return "standard"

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
    if song_format(topic, brief, genre) == "versus_battle":
        return _build_battle_lyrics(topic, brief, strategy, keyword)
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


def _build_battle_lyrics(topic: str, brief: dict[str, Any],
                         strategy: dict[str, Any],
                         keyword: str) -> dict[str, Any]:
    """Two rival personas, escalating rounds, verdict + rule of thumb.

    Structure only from the reference; every line original English.
    Keyword stays in line 1 (first 3s), team-pick ask drives comments.
    """
    sides = battle_sides(topic, brief)
    if sides is None:  # qawwali day, non-comparison topic: old way vs new way
        sides = (f"Old-school {topic}", f"Modern {topic}")
    a, b = sides
    scenario = _clean(brief.get("scenario") or strategy.get("hook"), 70)         or f"Interview asks: {topic}, which side wins?"
    concepts = _concepts(brief, strategy) or [
        f"{a} keeps it simple", f"{b} handles the hard case",
        "Watch the cost when traffic grows",
        "Failure handling decides it at scale"]
    chorus = [
        f"{scenario} Comment {keyword} for the free PDF!",
        f"Team {a} on the left, team {b} on the right,",
        "Two singers, one question, let the battle ignite!",
    ]
    verses, rounds = [], []
    for i, label in enumerate(BATTLE_ROUNDS):
        side = a if i % 2 == 0 else b
        point = concepts[min(i, len(concepts) - 1)]
        line = f"{label}: Team {side} sings, {point}!"
        verses.append(line)
        rounds.append({"round": label, "team": side, "point": point,
                       "spice": i + 1})
    verdict = _clean(brief.get("verdict") or strategy.get("verdict"), 90)         or f"Verdict: it is a design choice, context picks the winner"
    rule = _clean(brief.get("rule_of_thumb")
                  or strategy.get("rule_of_thumb"), 90)         or f"Rule of thumb: simple and rare, pick {a}; live and heavy, pick {b}"
    bonus = _clean(brief.get("bonus_option"), 70)
    outro = [f"{verdict}.",
             f"{rule}.",
             *([f"Bonus option to check: {bonus}."] if bonus else []),
             f"Which team are you? Comment {keyword} for the free PDF,",
             "Follow @dataaimentor, tomorrow a brand new song for you!"]
    lines = chorus + verses + outro
    return {"chorus": chorus, "verses": verses, "outro": outro,
            "lines": lines, "format": "versus_battle",
            "sides": [a, b], "rounds": rounds,
            "verdict": verdict, "rule_of_thumb": rule,
            "caption_notes": [f"{r['round']}: Team {r['team']} - {r['point']}"
                              for r in rounds] + [verdict, rule],
            "ace_step_lyrics": "[chorus]\n" + "\n".join(chorus) +
            "\n[verse]\n" + "\n".join(verses) +
            "\n[outro]\n" + "\n".join(outro)}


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
    fmt = lyrics.get("format") or "standard"
    rounds = lyrics.get("rounds") or []
    for i, scene in enumerate(scenes):
        line = lines[min(i, len(lines) - 1)] if lines else scene.get("narration", "")
        scene["narration"] = line
        scene["caption"] = line
        scene["song_line"] = True
        if fmt == "versus_battle":
            scene["song_format"] = fmt
            scene["song_visual"] = BATTLE_VISUALS["layout"]
            # chorus scenes first, then one scene per round, then verdict
            r = i - len(lyrics.get("chorus") or [])
            if 0 <= r < len(rounds):
                scene["song_round"] = rounds[r]["round"]
                scene["song_team"] = rounds[r]["team"]
                scene["song_spice"] = rounds[r]["spice"]
    spec["voiceover_script"] = " ".join(lines)
    spec["song"] = {
        "mode": "song_reel", "slot_ist": SONG_SLOT_IST, "genre": genre,
        "lyrics": lyrics, "keyword": keyword,
        "backend_chain": ["ace-step-local", "musicgen-audiocraft-local",
                          "procedural-backing+free-tts-chant"],
        "paid_models": False, "format": fmt,
        "visuals": BATTLE_VISUALS if fmt == "versus_battle" else None,
        "caption_notes": lyrics.get("caption_notes"),
        "reference_pattern": ("scenario hook, rival personas, escalating "
                              "rounds, verdict + rule of thumb, team-pick "
                              "comment ask" if fmt == "versus_battle" else
                              "persona hook, verse-per-concept, chorus, "
                              "notes caption"),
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
    if song.get("format") == "versus_battle":
        lyr = song.get("lyrics") or {}
        if len(lyr.get("sides") or []) != 2:
            problems.append("battle needs two sides")
        if not lyr.get("verdict") or not lyr.get("rule_of_thumb"):
            problems.append("battle needs verdict + rule of thumb")
        if not any("Which team" in ln for ln in lines):
            problems.append("battle needs team-pick comment ask")
    if not spec.get("scenes"):
        problems.append("no scenes")
    for i, scene in enumerate(spec.get("scenes") or []):
        if isinstance(scene, dict) and len(
                str(scene.get("body") or "").strip()) < 5:
            problems.append(f"scene {i + 1} body empty/short")
    return problems
