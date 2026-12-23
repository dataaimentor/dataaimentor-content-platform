"""Self-sustainable loop-until-publish orchestration (owner, 19 Dec 2026).

Goal: the entire pipeline is autonomous end to end. If anything breaks at
any agent/process, the failure loops back to the required agent /
department manager, is auto-fixed or retried with an alternate free model,
renderer, or topic, and loops again. The ONLY successful exit is a
confirmed Instagram publish. A slot is never silently empty.

Safety bounds (looping forever is not autonomy, it is a hang):
  * hard cap on total attempts and on attempts per failure class,
  * wall-clock deadline inside the workflow timeout,
  * exponential backoff between publish retries,
  * every loop is loud: ``::warning::`` annotations + a ledger that rides
    in the result file / archive,
  * on cap exhaustion the loop raises :class:`LoopExhausted` loudly so the
    ops monitor playbooks rerun the workflow instead of a silent success.

Repair ladder per failure class (escalating, cheapest first):
  model/402/429/timeout -> alternate free model rotation -> deterministic
    topic-specific fallback (loud) -> alternate topic
  render/timeout        -> fast Pillow+FFmpeg renderer -> simplified spec
    -> alternate topic
  visual QA             -> loop to design/editing managers with the exact
    blockers -> re-roll uniqueness -> alternate format/topic
  publish (Meta)        -> backoff retry -> alternate provider -> re-queue
  unknown               -> retry once -> alternate topic -> fallback

Entirely free models only (owner amendment): repair strategies never
select a paid/prepaid candidate; they rotate the free pool or fall back
deterministically and loudly.
"""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable

# stage -> (department, manager/monitor, owning agent)
STAGE_ROUTING: dict[str, dict[str, str]] = {
    "research": {"department": "research", "manager": "fact_check",
                 "agent": "topic_scout"},
    "strategy": {"department": "script", "manager": "fact_check",
                 "agent": "hook_agent"},
    "script": {"department": "script", "manager": "fact_check",
               "agent": "scriptwriter"},
    "design": {"department": "design", "manager": "palette_agent",
               "agent": "visual_director"},
    "editing": {"department": "editing", "manager": "palette_agent",
                "agent": "storyboard_agent"},
    "render": {"department": "editing", "manager": "palette_agent",
               "agent": "motion_agent"},
    "voice": {"department": "voice", "manager": "community_agent",
              "agent": "voice_agent"},
    "caption_pdf": {"department": "caption_pdf", "manager": "community_agent",
                    "agent": "caption_cta"},
    "qa": {"department": "qa", "manager": "analytics_feedback",
           "agent": "frame_qa_critic"},
    "publish": {"department": "ops", "manager": "analytics_feedback",
                "agent": "publisher_agent"},
    "archive": {"department": "ops", "manager": "analytics_feedback",
                "agent": "archivist_agent"},
    "unknown": {"department": "ops", "manager": "analytics_feedback",
                "agent": "publisher_agent"},
}

# failure class -> escalating repair strategies
REPAIR_LADDERS: dict[str, tuple[str, ...]] = {
    "model_credits": ("alternate_free_model", "alternate_free_model",
                      "deterministic_fallback", "alternate_topic"),
    "model_rate_limit": ("backoff_alternate_free_model",
                         "alternate_free_model", "deterministic_fallback"),
    "model_timeout": ("alternate_free_model", "shorter_prompt",
                      "deterministic_fallback", "alternate_topic"),
    "model_error": ("alternate_free_model", "deterministic_fallback",
                    "alternate_topic"),
    "render_timeout": ("fast_renderer", "simplified_spec", "alternate_topic"),
    "render_error": ("fast_renderer", "simplified_spec", "alternate_topic"),
    "visual_qa": ("design_rework", "reroll_uniqueness", "alternate_format",
                  "alternate_topic"),
    "qa_blocked": ("qa_rework", "reroll_uniqueness", "alternate_topic"),
    "audio": ("alternate_voice", "fallback_wav", "alternate_topic"),
    "publish_meta": ("backoff_retry_publish", "alternate_provider",
                     "backoff_retry_publish"),
    "publish_media": ("rehost_media", "backoff_retry_publish",
                      "alternate_provider"),
    "topic": ("alternate_topic", "alternate_topic"),
    "unknown": ("retry", "alternate_topic", "deterministic_fallback"),
}

_CLASS_PATTERNS: tuple[tuple[str, str], ...] = (
    ("model_credits", r"402|credits|prepaid|pre-paid|insufficient.*balance"),
    ("model_rate_limit", r"429|rate.?limit|too many requests"),
    ("model_timeout", r"model.*timeout|inference.*timeout|budget exhausted"),
    ("render_timeout", r"render.*timeout|remotion.*timeout|exceeded.*execution time"),
    ("visual_qa", r"layout overlap|visual|hero|safe.?zone|clipped|empty.*panel|"
                  r"caption band|rail overlap|hook|outro|poster"),
    ("qa_blocked", r"qa_blocked|quality gate|catastrophic|blocker"),
    ("audio", r"audio|tts|voice|silent|no sound"),
    ("publish_media", r"media.*url|video.*url|container.*error|media.*fetch"),
    ("publish_meta", r"meta|instagram|graph api|publish.*fail|oauth|token.*expired"),
    ("render_error", r"render|ffmpeg|remotion|playwright|chromium"),
    ("topic", r"topic.*match|topic bank|duplicate topic"),
    ("model_error", r"model|inference|openrouter|groq|gateway|dns|gaierror"),
)


def classify_failure(message: str, stage: str = "unknown") -> str:
    """Map an error/blocker text to a failure class for routing+repair."""
    text = str(message or "").lower()
    for cls, pattern in _CLASS_PATTERNS:
        if re.search(pattern, text):
            return cls
    if stage == "publish":
        return "publish_meta"
    if stage in ("design", "editing", "qa"):
        return "visual_qa"
    if stage == "render":
        return "render_error"
    if stage in ("research", "strategy", "script"):
        return "model_error"
    return "unknown"


def route_failure(stage: str, message: str = "") -> dict[str, Any]:
    """Who owns this failure: department, manager, agent, repair ladder."""
    cls = classify_failure(message, stage)
    route = dict(STAGE_ROUTING.get(stage, STAGE_ROUTING["unknown"]))
    # Visual/QA failures always loop to design+editing managers, whatever
    # stage surfaced them; publish failures always loop to ops.
    if cls in ("visual_qa", "qa_blocked"):
        route = {"department": "design+editing+qa",
                 "manager": "palette_agent+analytics_feedback",
                 "agent": "visual_director+frame_qa_critic"}
    elif cls.startswith("publish"):
        route = dict(STAGE_ROUTING["publish"])
    elif cls.startswith("model"):
        route = {"department": "research+script", "manager": "fact_check",
                 "agent": "topic_scout+hook_agent"}
    return {**route, "stage": stage, "failure_class": cls,
            "repair_ladder": list(REPAIR_LADDERS[cls])}


@dataclass
class LoopPolicy:
    """Bounded safety caps. Env overrides keep workflows untouched."""

    max_attempts: int = 5            # total generate->publish cycles (shorter attempts)
    max_per_class: int = 3           # same failure class before escalating out
    deadline_seconds: float = 1200.0  # shorter attempts, well inside workflow timeout
    publish_retries: int = 5
    backoff_base_seconds: float = 5.0
    backoff_cap_seconds: float = 30.0
    alternate_topic_after: int = 2   # failures on one topic before switching

    @classmethod
    def from_env(cls) -> "LoopPolicy":
        def _num(name: str, default: float) -> float:
            try:
                return float(os.environ.get(name, "") or default)
            except ValueError:
                return default
        return cls(
            max_attempts=max(1, int(_num("LOOP_MAX_ATTEMPTS", 5))),
            max_per_class=max(1, int(_num("LOOP_MAX_PER_CLASS", 3))),
            deadline_seconds=_num("LOOP_DEADLINE_SECONDS", 1200),
            publish_retries=max(1, int(_num("LOOP_PUBLISH_RETRIES", 5))),
            backoff_base_seconds=_num("LOOP_BACKOFF_BASE_SECONDS", 5),
            backoff_cap_seconds=_num("LOOP_BACKOFF_CAP_SECONDS", 30),
            alternate_topic_after=max(1, int(_num("LOOP_ALTERNATE_TOPIC_AFTER", 2))),
        )

    def backoff(self, attempt: int) -> float:
        return min(self.backoff_cap_seconds,
                   self.backoff_base_seconds * (2 ** max(0, attempt - 1)))


class LoopExhausted(RuntimeError):
    """Caps/deadline hit without a confirmed publish. Loud, never silent."""

    def __init__(self, message: str, ledger: list[dict[str, Any]]):
        super().__init__(message)
        self.ledger = ledger


@dataclass
class LoopLedger:
    entries: list[dict[str, Any]] = field(default_factory=list)

    def record(self, **entry: Any) -> dict[str, Any]:
        entry.setdefault("at_seconds", round(time.monotonic() - _START, 1))
        self.entries.append(entry)
        print(f"::warning title=Autonomous loop::{entry.get('stage')} "
              f"attempt {entry.get('attempt')} class={entry.get('failure_class')} "
              f"route={entry.get('department')}/{entry.get('manager')} "
              f"repair={entry.get('repair')} :: {entry.get('message', '')[:240]}",
              flush=True)
        return entry

    def as_dict(self) -> dict[str, Any]:
        return {"attempts": len(self.entries), "entries": self.entries}


_START = time.monotonic()


# --------------------------------------------------------------------------
# Strict visual QA: fill, overlap, safe zones, hook, outro, poster.
# Pure spec inspection; tolerant of missing keys (absence of proof of a
# defect is not a defect — renderer construction guarantees are checked
# where the spec actually carries the data).
# --------------------------------------------------------------------------

_GENERIC_HOOK = re.compile(
    r"\b(explained|overview|introduction|basics|fundamentals|"
    r"matters in production|deep dive|complete guide)\b", re.I)
_SAFE = {"x_min": 64, "x_max": 1016, "y_min": 220, "y_max": 1440,
         "caption_y_min": 1208, "caption_y_max": 1372, "rail_x": 950}


def strict_visual_blockers(spec: dict[str, Any]) -> list[str]:
    """Strict visual defects that must loop back to design/editing.

    Covers: empty/unfilled hero, duplicate text, overlap class, safe-zone
    violations (when geometry is present), weak/generic/overlong hook,
    keyword missing from the first 3s, missing poster, outro without
    logo+follow+comment-keyword (spoken and on-screen).
    """
    blockers: list[str] = []
    scenes = [s for s in (spec.get("scenes") or []) if isinstance(s, dict)]
    keyword = str(spec.get("keyword") or "").strip().upper()
    guides_lesson = bool(spec.get("guides_lesson")) or spec.get("format") == "guides_lesson"

    # --- hook: first scene, strong, short, keyword in first 3s ---
    hook = str(spec.get("hook") or "").strip()
    if scenes:
        first = scenes[0]
        hook = hook or str(first.get("headline") or "").strip()
    if not hook:
        blockers.append("visual hook: missing hook headline (first scene)")
    else:
        words = hook.split()
        if len(words) > 8:
            blockers.append(f"visual hook: {len(words)} words (>8) — not a "
                            "2-second hook, loop to hook_agent")
        if _GENERIC_HOOK.search(hook):
            blockers.append(f"visual hook: generic title {hook!r} — needs "
                            "curiosity/contrarian/pain claim")
    if keyword and scenes and not guides_lesson:
        # Headline + narration ONLY. Including scenes[0].keyword/pill
        # made this check tautological (21 Dec review: COSTTRAP shipped
        # with no spoken keyword and QA passed it).
        opening = " ".join(
            str(scenes[0].get(k) or "") for k in
            ("headline", "narration")).upper()
        if keyword not in opening:
            blockers.append(f"visual hook: keyword {keyword} not on-screen/"
                            "spoken in first scene (first 3s rule)")
        narration = str(scenes[0].get("narration") or "").upper()
        if keyword not in narration:
            blockers.append(f"visual hook: keyword {keyword} not spoken in "
                            "scene-1 narration (first 3s rule)")

    # --- poster (cover flash, <=0.4s; >0.5s eats the hook window) ---
    poster = spec.get("poster")
    poster_secs = None
    if isinstance(poster, dict):
        for key in ("duration_sec", "durationSec", "poster_duration_sec"):
            if isinstance(poster.get(key), (int, float)):
                poster_secs = float(poster[key]); break
        if poster_secs is None and isinstance(
                poster.get("duration_frames"), (int, float)):
            poster_secs = float(poster["duration_frames"]) / 30.0
    if poster_secs is None and isinstance(
            spec.get("poster_duration_sec"), (int, float)):
        poster_secs = float(spec["poster_duration_sec"])
    if poster_secs is not None and poster_secs > (1.0 if guides_lesson else 0.5):
        blockers.append(f"visual poster: {poster_secs:.2f}s overlay (>0.5s) "
                        "covers the hook scene — cap at 0.4s")
    if isinstance(poster, dict) and poster:
        if not (poster.get("hook") or poster.get("headline")):
            blockers.append("visual poster: cover has no hook headline")
        if keyword and not guides_lesson and keyword not in str(
                poster.get("keyword") or poster.get("pill") or "").upper():
            blockers.append("visual poster: cover missing keyword pill")

    # --- per-scene fill / duplicate / safe geometry ---
    for scene in scenes:
        beat = str(scene.get("scene_type") or "scene")
        headline = str(scene.get("headline") or "").strip()
        body = str(scene.get("body") or "").strip()
        cards = scene.get("checklist") or scene.get("cards") or []
        elements = [e for e in (headline, body) if e] + list(cards)
        if beat not in ("poster", "outro", "cta") and len(elements) < 1:
            blockers.append(f"visual fill: {beat} scene is empty (no hero "
                            "content) — panel must be filled")
        if len(headline.split()) > 8 or len(headline) > 64:
            blockers.append(f"visual overlap: {beat} headline too long ({len(headline)} chars) — shrink on retry")
        if cards and layout_est_px(headline, len(cards)) > _LAYOUT_BAND:
            blockers.append(f"layout overlap: {beat} headline+{len(cards)} cards "
                            f"est {layout_est_px(headline, len(cards))}px exceeds "
                            f"content band {_LAYOUT_BAND}px (would hit caption band)")
        if len(cards) > 3:
            blockers.append(f"visual overlap: {beat} {len(cards)} cards (>3) — shrink cards on retry")
        if any(len(str(c)) > 48 for c in cards):
            blockers.append(f"visual overlap: {beat} card text too long — shrink cards on retry")
        if headline and body and body_duplicates_headline(headline, body):
            blockers.append(f"visual overlap: {beat} body duplicates headline")
        hero = scene.get("hero") if isinstance(scene.get("hero"), dict) else {}
        width = hero.get("width_pct") or scene.get("hero_width_pct")
        if isinstance(width, (int, float)) and not (55 <= width <= 95):
            blockers.append(f"visual fill: {beat} hero width {width}% "
                            "outside 70-90% target band (55-95 hard)")
        for box_name in ("hero", "panel", "caption", "pill"):
            box = scene.get(box_name)
            if not isinstance(box, dict):
                continue
            x, y = box.get("x"), box.get("y")
            w, h = box.get("w") or box.get("width"), box.get("h") or box.get("height")
            if isinstance(x, (int, float)) and x < _SAFE["x_min"]:
                blockers.append(f"visual safe: {beat} {box_name} x={x} left of "
                                f"safe column {_SAFE['x_min']}")
            if isinstance(x, (int, float)) and isinstance(w, (int, float)) \
                    and x + w > _SAFE["x_max"]:
                blockers.append(f"visual safe: {beat} {box_name} right edge "
                                f"{x + w} past safe column {_SAFE['x_max']} (clipped/rail)")
            if isinstance(y, (int, float)) and y < _SAFE["y_min"]:
                blockers.append(f"visual safe: {beat} {box_name} y={y} under IG top bar")
            if isinstance(y, (int, float)) and isinstance(h, (int, float)) \
                    and y + h > _SAFE["y_max"]:
                blockers.append(f"visual safe: {beat} {box_name} bottom "
                                f"{y + h} in bottom-25% IG UI zone")
            if box_name == "caption" and isinstance(y, (int, float)) \
                    and not (_SAFE["caption_y_min"] - 80 <= y <= _SAFE["caption_y_max"]):
                blockers.append(f"visual safe: {beat} caption y={y} outside "
                                "reserved caption band 1208-1372")

    # --- outro: logo + follow + comment keyword, spoken and on-screen ---
    outro = spec.get("outro") if isinstance(spec.get("outro"), dict) else {}
    cta_scenes = [s for s in scenes
                  if str(s.get("scene_type") or "") in ("cta", "outro")]
    outro_text = " ".join(str(outro.get(k) or "") for k in outro)
    for s in cta_scenes:
        outro_text += " " + " ".join(
            str(s.get(k) or "") for k in ("headline", "body", "narration", "pill"))
    if scenes and not outro and not cta_scenes:
        blockers.append("visual outro: no outro/CTA scene (logo+follow+comment)")
    elif outro_text:
        low = outro_text.lower()
        if "follow" not in low:
            blockers.append("visual outro: missing follow ask")
        if "comment" not in low:
            blockers.append("visual outro: missing comment-keyword ask")
        if keyword and keyword not in outro_text.upper():
            blockers.append(f"visual outro: keyword {keyword} missing from outro")
    return blockers



def _clip_words(text: str, max_words: int, max_chars: int) -> str:
    words = str(text or "").split()
    out = " ".join(words[:max_words])
    if len(out) > max_chars:
        out = out[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:")
    return out


# Layout budget mirrors agents/shotcraft.layout_overlap_blockers:
# headline est + 90 + min(cards,3)*118 + 40 must fit 816px band.
# A 3-line headline (349px) + 3 cards = 833px -> always blocked.
# Enforce by construction at INITIAL generation, not only QA retry.
_LAYOUT_BAND = 816

def _est_headline_height(headline: str, size: int = 112) -> int:
    words = str(headline or "").split()[:9]
    if not words:
        return 0
    lines, cur = 1, 0.0
    for w in words:
        ww = len(w) * 0.68 * size
        if cur and cur + 0.3 * size + ww > 952:
            lines += 1; cur = ww
        else:
            cur += (0.3 * size if cur else 0) + ww
    return int(min(lines, 3) * size * 1.04)

def layout_est_px(headline: str, cards: int) -> int:
    return _est_headline_height(headline) + 90 + min(cards, 3) * 118 + 40


# --- Guaranteed non-duplicate body (mechanism body == headline class) ---
_STOP = {"the","a","an","and","or","of","to","in","on","for","with","is","are",
         "your","you","this","that","it","as","at","by","from","how","why"}

def _content_tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", str(text or "").lower())
            if len(t) > 2 and t not in _STOP}

def body_duplicates_headline(headline: str, body: str) -> bool:
    """Prefix duplicate OR semantic restatement (token containment).

    The old prefix-only check missed bodies like headline
    'Use repartition for skew' / body 'Repartition for skew spreads
    hot keys' — same claim, different first 24 chars, QA blocked it.
    """
    h, b = str(headline or "").strip().lower(), str(body or "").strip().lower()
    if not h or not b:
        return False
    if h[:24] in b or b[:24] in h:
        return True
    ht, bt = _content_tokens(h), _content_tokens(b)
    if not ht or not bt:
        return False
    containment = len(ht & bt) / len(ht)
    jaccard = len(ht & bt) / len(ht | bt)
    return containment >= 0.6 or jaccard >= 0.5

_FILL_CANDIDATES = {
    "mechanism": ["Here is how it works in practice.",
                  "Watch what changes on screen.",
                  "This is the part most people miss."],
    "cta": ["Free PDF in your DMs. Follow @dataaimentor."],
    "outro": ["Free PDF in your DMs. Follow @dataaimentor."],
}
_FILL_DEFAULT = ["Watch the next step carefully.",
                 "Here is the detail that matters.",
                 "Save this for your next build."]

def guarantee_non_duplicate_bodies(spec: dict[str, Any]) -> dict[str, Any]:
    """Every scene body: >=5 chars and NOT a headline restatement.

    Strips headline-overlapping sentences first (keeps real content);
    if nothing distinct remains, picks the first deterministic fill
    verified non-duplicate against that headline. Idempotent.
    """
    repairs: list[str] = []
    for scene in [x for x in (spec.get("scenes") or []) if isinstance(x, dict)]:
        beat = str(scene.get("scene_type") or "scene")
        headline = str(scene.get("headline") or "").strip()
        body = str(scene.get("body") or "").strip()
        if len(body) >= 5 and not body_duplicates_headline(headline, body):
            continue
        kept = [sent.strip() for sent in re.split(r"(?<=[.!?])\s+", body)
                if sent.strip() and not body_duplicates_headline(headline, sent)]
        new_body = _clip_words(" ".join(kept), 18, 140)
        if len(new_body) < 5 or body_duplicates_headline(headline, new_body):
            cands = _FILL_CANDIDATES.get(beat, []) + _FILL_DEFAULT
            new_body = next((c for c in cands
                             if not body_duplicates_headline(headline, c)),
                            "Watch closely, this matters.")
        if new_body != body:
            scene["body"] = new_body
            repairs.append(f"{beat}: body guaranteed non-duplicate")
    if repairs:
        spec.setdefault("qa_repairs", []).extend(repairs)
    return spec

def ensure_opening_cta(spec: dict[str, Any], keyword: str | None = None) -> dict[str, Any]:
    """Guarantee scene-1 narration: hook claim first, keyword spoken early.

    Deterministic post-step mirroring ensure_outro_cta, applied after
    every spec path (generator, MotionStudio/model override, song) so
    model output cannot drop the spoken keyword (COSTTRAP, 20 Dec:
    scene-1 narration was only the claim, no keyword in first 3s).
    Idempotent: narration already carrying the keyword within the
    first ~10 words (<=8-word claim + "Comment KW") is untouched, so
    song chorus lines that already name the keyword pass through.
    """
    kw = str(keyword or spec.get("keyword") or "").strip().upper()
    if spec.get("guides_lesson") or spec.get("format") == "guides_lesson":
        # Guides structure: 1s poster, content, 1s logo outro.
        # Keyword spoken recap/outro only, not opening content.
        scenes0 = [s for s in spec.get("scenes", []) if isinstance(s, dict)]
        if scenes0 and kw:
            import re as _re
            scenes0[0]["narration"] = _re.sub(
                rf"\s*Comment {kw} for the free PDF\.?\s*", " ",
                str(scenes0[0].get("narration") or ""), flags=_re.I).strip()
        spec["poster"] = {"headline": str(spec.get("hook") or ""), "keyword": kw,
                          "duration_sec": 1.0}
        return spec
    scenes = [x for x in (spec.get("scenes") or []) if isinstance(x, dict)]
    if not scenes:
        return spec
    first = scenes[0]
    hook = str(spec.get("hook") or first.get("headline") or "").strip()
    if kw:
        first["keyword"] = kw
        narration = str(first.get("narration") or "").strip()
        words_upper = [w.strip(".,!?;:").upper() for w in narration.split()]
        kw_at = words_upper.index(kw) if kw in words_upper else -1
        is_song = bool(first.get("song_line") or spec.get("song")
                       or spec.get("format") == "song_reel")
        if kw_at < 0 or (kw_at > 10 and not is_song):
            # Claim = first narration sentence when short, else the hook
            # headline; never more than 8 words before the keyword ask.
            first_sentence = re.split(r"(?<=[.!?])\s+", narration)[0].strip()
            claim_src = (first_sentence
                         if 0 < len(first_sentence.split()) <= 8
                         else hook or first_sentence)
            claim = _clip_words(claim_src, 8, 64).rstrip(".!?")
            claim = (claim[:1].upper() + claim[1:]) if claim else "Watch this"
            first["narration"] = f"{claim}. Comment {kw} for the free PDF."
            # Voice must fit the scene: ~2.6 words/s, cap 7s.
            need = round(len(first["narration"].split()) / 2.6, 1)
            current = first.get("duration_sec") or first.get("durationSec")
            if not isinstance(current, (int, float)) or current < need:
                first["duration_sec"] = min(7.0, max(3.2, need))
            spec.setdefault("qa_repairs", []).append(
                "opening: spoken keyword guaranteed in scene-1 narration")
    poster = {"headline": hook, "keyword": kw, "duration_sec": 0.4}
    if spec.get("poster") != poster:
        spec["poster"] = poster
    return spec


def ensure_outro_cta(spec: dict[str, Any], keyword: str | None = None) -> dict[str, Any]:
    """Guarantee spoken outro: Comment KEYWORD + Follow @dataaimentor."""
    kw = str(keyword or spec.get("keyword") or "").strip().upper()
    scenes = [x for x in (spec.get("scenes") or []) if isinstance(x, dict)]
    cta = next((x for x in reversed(scenes)
                if str(x.get("scene_type") or "") in ("cta", "outro", "recap")), None)
    ask = (f"Comment {kw} and I will DM you the free PDF. "
           "Follow @dataaimentor." if kw else
           "Comment below for the free PDF. Follow @dataaimentor.")
    if cta is None:
        cta = {"scene_type": "cta", "headline": f"Comment {kw}" if kw else "Your turn",
               "body": "Free PDF in your DMs. Follow @dataaimentor.",
               "narration": ask, "duration_sec": 4.0,
               "keyword": kw, "kicker": "Your turn"}
        spec.setdefault("scenes", []).append(cta)
        spec.setdefault("qa_repairs", []).append("outro: cta scene created")
    narration = str(cta.get("narration") or "").strip()
    low = narration.lower()
    if "comment" not in low or "follow" not in low or (kw and kw not in narration.upper()):
        cta["narration"] = (narration + " " + ask).strip() if narration else ask
        spec.setdefault("qa_repairs", []).append("outro: spoken keyword+follow guaranteed")
    if kw:
        cta["keyword"] = kw
    spec["outro"] = {"headline": cta.get("headline") or f"Comment {kw}",
                     "narration": cta["narration"], "keyword": kw,
                     "follow": "Follow @dataaimentor", "logo": True}
    return spec

def shrink_repair_spec(spec: dict[str, Any], attempt: int = 2) -> dict[str, Any]:
    """Deterministic QA-retry repair: shrink cards/headline, dedupe body.

    Each retry gets tighter: headline <=8/6 words, cards <=3/2 capped at
    48/36 chars, body sentences duplicating headline/cards/each other are
    dropped. Mutates and returns spec; repairs recorded in spec.
    """
    repairs: list[str] = []
    step = max(0, attempt - 2)
    max_head_words, max_head_chars = max(5, 8 - step), max(40, 64 - 12 * step)
    max_cards, max_card_chars = max(2, 3 - step), max(32, 48 - 12 * step)
    for scene in [x for x in (spec.get("scenes") or []) if isinstance(x, dict)]:
        beat = str(scene.get("scene_type") or "scene")
        headline = str(scene.get("headline") or "").strip()
        shrunk = _clip_words(headline, max_head_words, max_head_chars)
        if shrunk != headline:
            scene["headline"] = shrunk; repairs.append(f"{beat}: headline shrunk")
            headline = shrunk
        for key in ("checklist", "cards"):
            cards = scene.get(key)
            if not isinstance(cards, list):
                continue
            seen: set[str] = set(); kept: list[Any] = []
            for card in cards:
                text = _clip_words(str(card), 7, max_card_chars)
                norm = text.lower()
                if not text or norm in seen or (len(norm) >= 4 and norm in headline.lower()):
                    continue
                seen.add(norm); kept.append(text)
                if len(kept) >= max_cards:
                    break
            if kept != cards:
                scene[key] = kept; repairs.append(f"{beat}: cards shrunk/deduped to {len(kept)}")
        # Layout budget by construction (833>816 class): drop cards
        # first (keep hook), then clip headline words until it fits.
        for key in ("checklist", "cards"):
            cards = scene.get(key)
            if not isinstance(cards, list):
                continue
            while cards and layout_est_px(headline, len(cards)) > _LAYOUT_BAND:
                cards = cards[:-1]
                repairs.append(f"{beat}: cards dropped to {len(cards)} for 816px band")
            scene[key] = cards
        n_cards = len(scene.get("checklist") or scene.get("cards") or [])
        while headline and layout_est_px(headline, n_cards) > _LAYOUT_BAND \
                and len(headline.split()) > 3:
            headline = " ".join(headline.split()[:-1])
            scene["headline"] = headline
            repairs.append(f"{beat}: headline clipped for 816px band")
        if len(str(scene.get("headline") or "").strip()) < 2:
            scene["headline"] = "Key point"; headline = "Key point"
            repairs.append(f"{beat}: headline filled")
        if len(str(scene.get("narration") or "").strip()) < 5:
            scene["narration"] = str(scene.get("body") or scene["headline"])
            if len(scene["narration"]) < 5:
                scene["narration"] = "Here is the key point."
            repairs.append(f"{beat}: narration filled")
        body = str(scene.get("body") or "").strip()
        if len(body) < 5:
            topic = str(spec.get("topic") or "Data and AI").strip()
            scene["body"] = f"{topic}, explained step by step."
            if headline and headline.lower()[:24] in scene["body"].lower():
                scene["body"] = "Watch the next step carefully."
            repairs.append(f"{beat}: empty body filled")
            body = scene["body"]
        if body:
            cards_text = " ".join(str(c) for c in (scene.get("checklist") or scene.get("cards") or [])).lower()
            seen_s: set[str] = set(); kept_s: list[str] = []
            for sent in re.split(r"(?<=[.!?])\s+", body):
                norm = sent.strip().lower().rstrip(".!?")
                if not norm or norm in seen_s:
                    continue
                if headline and (headline.lower()[:24] in norm or norm[:24] in headline.lower()):
                    continue
                if norm[:32] and norm[:32] in cards_text:
                    continue
                seen_s.add(norm); kept_s.append(sent.strip())
            new_body = _clip_words(" ".join(kept_s), 18, 140)
            if len(new_body) < 5:
                # Dedupe can empty body when every sentence duplicates
                # headline/cards -> schema minLength 5 killed the loop.
                # Guaranteed non-duplicate fill, never empty.
                topic = str(spec.get("topic") or "Data and AI").strip()
                kw = str(spec.get("keyword") or "").strip().upper()
                new_body = (f"Free PDF in your DMs. Follow @dataaimentor."
                            if beat in ("cta", "outro") else
                            f"{topic}, explained step by step.")
                if headline and headline.lower()[:24] in new_body.lower():
                    new_body = "Watch the next step carefully."
            if new_body != body:
                scene["body"] = new_body; repairs.append(f"{beat}: body deduped/shrunk")
    if repairs:
        spec.setdefault("qa_repairs", []).extend(repairs)
    ensure_opening_cta(spec)
    ensure_outro_cta(spec)
    guarantee_non_duplicate_bodies(spec)
    return spec


# --------------------------------------------------------------------------
# Loop-until-publish driver
# --------------------------------------------------------------------------

def _approved_items(result: dict[str, Any]) -> list[dict[str, Any]]:
    return [i for i in (result or {}).get("items", [])
            if isinstance(i, dict) and i.get("approved")
            and i.get("format") in ("reel", "carousel")]


def _publish_succeeded(publish_result: Any) -> bool:
    """Only a confirmed publish counts: status ok (+ id/permalink if given)."""
    if isinstance(publish_result, dict):
        results = publish_result.get("results")
        if isinstance(results, list):
            return bool(results) and all(
                isinstance(r, dict) and r.get("status") == "ok" for r in results)
        return publish_result.get("status") == "ok"
    if isinstance(publish_result, list):
        return bool(publish_result) and all(
            isinstance(r, dict) and r.get("status") == "ok"
            for r in publish_result)
    return False


def run_until_published(
    generate: Callable[[dict[str, Any]], dict[str, Any]],
    publish: Callable[[dict[str, Any], dict[str, Any]], Any],
    *,
    policy: LoopPolicy | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Loop generate -> QA -> publish until Instagram confirms, or caps hit.

    ``generate(ctx)`` returns a pipeline result dict; ``ctx`` carries the
    attempt number, repair strategy, failure route, tried topics and a
    ``guaranteed_fallback`` flag on the final attempt (never empty slot).
    ``publish(result, ctx)`` returns a publish summary; success requires
    status ok for every item. Any exception or non-approved result loops
    back with the routed repair instead of exiting.
    """
    policy = policy or LoopPolicy.from_env()
    ledger = LoopLedger()
    started = clock()
    class_counts: dict[str, int] = {}
    tried_topics: list[str] = []
    last_error = "no attempt ran"
    ctx_repair, ctx_route = "initial", None

    for attempt in range(1, policy.max_attempts + 1):
        if clock() - started > policy.deadline_seconds:
            raise LoopExhausted(
                f"Autonomous loop deadline {policy.deadline_seconds:.0f}s hit "
                f"after {attempt - 1} attempts without a confirmed publish; "
                f"last error: {last_error}", ledger.entries)
        ctx: dict[str, Any] = {
            "attempt": attempt,
            "repair": ctx_repair,
            "route": ctx_route,
            "tried_topics": list(tried_topics),
            "alternate_topic": (
                attempt > policy.alternate_topic_after),
            "guaranteed_fallback": attempt == policy.max_attempts,
            "attempt_deadline_seconds": policy.deadline_seconds / max(1, policy.max_attempts),
            "deadline_remaining_seconds": max(0.0, policy.deadline_seconds - (clock() - started)),
            "ledger": ledger.entries,
        }
        try:
            result = generate(ctx)
        except Exception as exc:  # noqa: BLE001 - loop, never die on stage 1
            last_error = f"generate: {exc}"
            ctx_repair, ctx_route = _next_repair(
                ledger, class_counts, policy, attempt, "research", str(exc))
            continue
        topic = str((result or {}).get("brief", {}).get("topic")
                    or (result or {}).get("topic") or "")
        if topic and topic not in tried_topics:
            tried_topics.append(topic)
        approved = _approved_items(result)
        if not approved:
            blockers = [str(b) for item in (result or {}).get("items", [])
                        if isinstance(item, dict)
                        for b in (item.get("blockers") or [])]
            message = "; ".join(blockers) or "no QA-approved item (empty slot)"
            last_error = f"qa: {message}"
            ctx_repair, ctx_route = _next_repair(
                ledger, class_counts, policy, attempt, "qa", message)
            continue
        # Publish loop: retry the same approved media with backoff before
        # regenerating anything (cheapest repair first).
        publish_error = ""
        for pub_attempt in range(1, policy.publish_retries + 1):
            try:
                publish_result = publish(result, {**ctx,
                                                  "publish_attempt": pub_attempt})
            except Exception as exc:  # noqa: BLE001
                publish_result, publish_error = None, str(exc)
            if _publish_succeeded(publish_result):
                print(f"::notice title=Autonomous loop::PUBLISHED on attempt "
                      f"{attempt} (publish try {pub_attempt}) topic={topic!r}",
                      flush=True)
                return {"published": True, "attempt": attempt,
                        "publish_attempt": pub_attempt, "topic": topic,
                        "result": result, "publish": publish_result,
                        "loop_ledger": ledger.as_dict()}
            publish_error = publish_error or f"publish not ok: {publish_result!r:.240}"
            route = route_failure("publish", publish_error)
            ledger.record(attempt=attempt, stage="publish",
                          publish_attempt=pub_attempt, message=publish_error,
                          repair=route["repair_ladder"][
                              min(pub_attempt - 1,
                                  len(route["repair_ladder"]) - 1)],
                          **{k: route[k] for k in
                             ("department", "manager", "agent", "failure_class")})
            if pub_attempt < policy.publish_retries:
                sleep(policy.backoff(pub_attempt))
        last_error = f"publish: {publish_error}"
        ctx_repair, ctx_route = _next_repair(
            ledger, class_counts, policy, attempt, "publish", publish_error,
            already_recorded=True)
    raise LoopExhausted(
        f"Autonomous loop exhausted {policy.max_attempts} attempts without a "
        f"confirmed Instagram publish; last error: {last_error}. Ops monitor "
        "playbooks must rerun the workflow — slot must not stay empty.",
        ledger.entries)


def _next_repair(ledger: LoopLedger, class_counts: dict[str, int],
                 policy: LoopPolicy, attempt: int, stage: str,
                 message: str, already_recorded: bool = False,
                 ) -> tuple[str, dict[str, Any]]:
    route = route_failure(stage, message)
    cls = route["failure_class"]
    class_counts[cls] = class_counts.get(cls, 0) + 1
    ladder = route["repair_ladder"]
    repair = ladder[min(class_counts[cls] - 1, len(ladder) - 1)]
    if class_counts[cls] > policy.max_per_class:
        repair = "alternate_topic"  # escalate: stop banging the same wall
    if not already_recorded:
        ledger.record(attempt=attempt, stage=stage, message=message,
                      repair=repair,
                      **{k: route[k] for k in
                         ("department", "manager", "agent", "failure_class")})
    return repair, route
