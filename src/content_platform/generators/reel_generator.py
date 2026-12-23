"""Reel specification generator producing reel.schema.json-validated specs."""

from __future__ import annotations

import re
from typing import Any

from content_platform.core.state_manager import StateManager
from content_platform.agents.candidate_agents import card_candidates, pick_best_hook
from content_platform.lead_magnet.per_reel import derive_keyword, suggested_keyword_from
from content_platform.quality.topic_specific import (
    sanitize_brief,
    sanitize_strategy,
    sentence_trim,
    word_trim,
)


def _emphasis(text: str) -> list[str]:
    """Words worth popping in kinetic type: numbers, acronyms, negations."""
    out: list[str] = []
    for w in re.findall(r"[A-Za-z0-9_']+", text or ""):
        if any(c.isdigit() for c in w) or (len(w) >= 3 and w.isupper()) or w.lower() in {
            "not", "never", "stop", "wrong", "slow", "breaks", "fails", "free",
        }:
            if w not in out:
                out.append(w)
    return out[:4]


def _terminal_lines(code: str, fallback: str) -> list[str]:
    """Wrap code to panel width; NEVER ellipsis-truncate (QA run #86)."""
    import textwrap
    raw = [ln.rstrip() for ln in (code or "").splitlines() if ln.strip()]
    if not raw:
        raw = [f"$ {fallback}"]
    lines: list[str] = []
    for ln in raw:
        lines.extend(textwrap.wrap(ln, 42, subsequent_indent="    ") or [ln])
    return lines[:5]


def _clip(text: str, limit: int) -> str:
    """Word-boundary trim; NEVER ellipsis-truncate on-screen text."""
    return word_trim(text, limit)


def _body(text: str, limit: int) -> str:
    """Sentence-boundary trim for body/narration; never trails off with …"""
    return sentence_trim(text, limit)


def _domain_of(url: str) -> str:
    m = re.search(r"https?://([^/]+)", url or "")
    return (m.group(1).removeprefix("www.") if m else "")[:28]


def _receipt(brief: dict, strategy: dict, topic: str, card: dict | None = None):
    """Receipt card data (@balasagar pattern): name + real domain + proof
    stat + benefit. Proof comes ONLY from the brief/strategy (expected
    output, verified receipts, official reference domain) — never an
    invented number. No proof -> None, scene renders terminal/table."""
    example = brief.get("practical_example", {}) or {}
    refs = brief.get("official_references", []) or []
    domain = next((_domain_of(str(r.get("url", ""))) for r in refs
                   if isinstance(r, dict) and r.get("url")), "")
    stat = ""
    for cand in [*(strategy.get("receipts") or []), example.get("expected_output")]:
        if cand and str(cand).strip():
            stat = _clip(str(cand).strip().lstrip("✓ ").strip(), 26)
            break
    if not stat or not domain:
        return None
    name = _clip(str((card or {}).get("title") or topic), 30)
    benefit = _body(str((card or {}).get("body")
                        or brief.get("learning_objective") or topic), 72)
    return {"name": name, "domain": domain, "stat": stat, "benefit": benefit}


def _speak_duration(narration: str, floor: float) -> float:
    """Scene duration follows the voice: ~2.6 words/sec at +18% rate."""
    return round(max(floor, len((narration or "").split()) / 2.6 + 0.4), 2)


class ReelGenerator:
    """Generates structured Reel specs (standard or deep >30s explainer) from a ResearchBrief."""

    SCHEMA_FILE = "reel.schema.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def _motion_scenes(
        self, brief: dict[str, Any], strategy: dict[str, Any], topic: str, hook: str, kw: str
    ) -> list[dict[str, Any]]:
        """Motion v2 (reference study, 18 Dec 2026): 32-38s, micro-scenes.

        0-3 hook claim -> promise list locked 0/3 -> per beat: unlock return
        (2s) + full-screen mechanism panel (4.5s) -> payoff -> acted-out CTA.
        Promise count is derived FROM delivered cards, so QA promise-count
        mismatch (run #86) is impossible by construction.
        """
        example = brief.get("practical_example", {}) or {}
        objective = brief.get("learning_objective", f"Master {topic} in production.")
        # Scaled candidates: hook variants scored (RAG-lite over past content).
        hook, _scored = pick_best_hook(topic, brief, hook)
        llm_cards = strategy.get("motion_cards")
        cards: list[dict[str, Any]] = []
        if isinstance(llm_cards, list):
            for c in llm_cards:
                if isinstance(c, dict) and c.get("title") and c.get("body"):
                    cards.append({"title": str(c["title"]), "body": str(c["body"]),
                                  "kind": str(c.get("kind", "concept")),
                                  "terminal_lines": c.get("terminal_lines")})
        if len(cards) < 3:
            cards = card_candidates(brief, topic)
        cards = cards[:3]
        checklist = [_clip(str(c["title"]), 26) for c in cards]
        n = len(cards)
        ghost = (topic.split()[0] if topic.split() else "DATA").upper()
        mistakes = [str(m) for m in brief.get("common_mistakes", []) if str(m).strip()]
        rows = [["fix", "the trap", "the fix"]]
        for i, card in enumerate(cards):
            trap = _clip(mistakes[i], 22) if i < len(mistakes) else "the usual way"
            rows.append([str(i + 1), trap, _clip(str(card["title"]), 22)])
        scenes: list[dict[str, Any]] = [
            {"scene_type": "hook", "headline": _clip(hook, 52),
             "body": f"{n} fixes. Comment {kw} — free PDF.",
             "narration": f"{hook} Comment {kw} for the free PDF.",
             "duration_sec": _speak_duration(f"{hook} Comment {kw} for the free PDF.", 3.2),
             "emphasis_words": _emphasis(hook), "sfx": "riser", "keyword": kw,
             "checklist": checklist, "unlocked": 0, "ghost": ghost, "kicker": "Watch this"},
            {"scene_type": "promise", "headline": f"{n} fixes. Locked.",
             "body": "We unlock them one by one.",
             "narration": f"Here are the {n} fixes. We unlock them one by one.",
             "duration_sec": 3.0, "emphasis_words": [str(n)], "sfx": "pop",
             "checklist": checklist, "unlocked": 0, "ghost": ghost, "kicker": "The list"},
        ]
        for i, card in enumerate(cards, start=1):
            title = _clip(str(card["title"]), 44)
            body = _body(str(card["body"]), 84)  # one claim, minimalist word budget
            scenes.append(
                {"scene_type": "unlock", "headline": f"Fix {i} unlocked",
                 "body": f"Now open: {title}",
                 "narration": f"Fix {i}: {title}.",
                 "duration_sec": 2.2, "card_index": i,
                 "emphasis_words": [str(i)], "sfx": "ding",
                 "checklist": checklist, "unlocked": i, "active_index": i,
                 "ghost": ghost, "kicker": "Now open"})
            term = card.get("terminal_lines") or _terminal_lines(
                example.get("code", "") if card.get("kind") == "code" else "",
                f"check {title.lower()}")
            if card.get("kind") == "code" and example.get("expected_output"):
                term = list(term)[:4] + [f"✓ {_clip(str(example['expected_output']), 40)}"]
            mech_narration = body
            if example.get("explanation") and i == len(cards):
                mech_narration = _body(
                    f"{body} {example['explanation']}", 240)
            scenes.append(
                {"scene_type": "mechanism", "headline": title, "body": body,
                 "narration": mech_narration,
                 "duration_sec": _speak_duration(mech_narration, 4.6),
                 "receipt": _receipt(brief, strategy, topic, card) if i == len(cards) else None, "card_index": i,
                 # one focal element: table scene carries no terminal
                 "terminal_lines": [] if i == 1 else [_clip(str(x), 46) for x in list(term)[:5]],
                 "table_rows": rows if i == 1 else [],
                 "panel_kind": "table" if i == 1 else "terminal",
                 "emphasis_words": _emphasis(title), "sfx": "whoosh",
                 "checklist": checklist, "unlocked": i, "active_index": i,
                 "ghost": ghost, "kicker": "Proof only"})
        scenes.append(
            {"scene_type": "payoff", "headline": "All unlocked",
             "body": _body(objective, 84),
             "narration": "That is all of them. Save this before your next interview or on-call.",
             "duration_sec": 4.0, "emphasis_words": [str(n)], "sfx": "ding",
             "counter": {"from": 0, "to": n, "label": "fixes unlocked", "suffix": f"/{n}"},
             "checklist": checklist, "unlocked": n, "ghost": ghost, "kicker": "Payoff"})
        scenes.append(
            {"scene_type": "cta", "headline": f"Comment {kw}",
             "body": f"I will DM you the free {topic} PDF. Follow @dataaimentor.",
             "narration": f"Comment {kw} and I will DM you the free {topic} PDF. Follow @dataaimentor for Data and AI learning.",
             "duration_sec": 5.0, "emphasis_words": [kw], "sfx": "pop", "keyword": kw,
             "checklist": checklist, "unlocked": n, "ghost": ghost, "kicker": "Your turn"})
        return scenes

    def _system_vs_scenes(self, brief, strategy, topic, hook, kw):
        """system_vs (@getkeyframes pattern, open-source equivalent):
        split-screen before/after frame 1, same model/topic, muted left vs
        vibrant right, mechanism beats, REAL receipts only (from brief
        example output / strategy receipts — never invented numbers),
        acted keyword CTA. Clean frames: no progress/slide numbers."""
        example = brief.get("practical_example", {}) or {}
        receipts = [str(x) for x in (strategy.get("receipts") or [])][:4]
        if not receipts and example.get("expected_output"):
            receipts = [f"✓ {_clip(str(example['expected_output']), 42)}"]
        left = str(strategy.get("vs_left", "Alone"))
        right = str(strategy.get("vs_right", "With the system"))
        checklist = ["Same task", "Same model", "Receipts"]
        ghost = (topic.split()[0] if topic.split() else "VS").upper()
        base = {"checklist": checklist, "ghost": ghost, "keyword": kw}
        return [
            {**base, "scene_type": "split", "headline": _clip(hook, 52),
             "body": f"{left} vs {right}. Comment {kw}.",
             "narration": f"{hook} Comment {kw} for the free PDF.",
             "duration_sec": _speak_duration(f"{hook} Comment {kw} for the free PDF.", 3.2), "unlocked": 0,
             "emphasis_words": _emphasis(hook), "kicker": "Before after",
             "terminal_lines": [f"L:{left}", f"R:{right}"]},
            {**base, "scene_type": "split", "headline": "Same model. Same topic.",
             "body": _body(brief.get("technical_explanation", ""), 130),
             "narration": "Same model, same topic. Only the system around it changes.",
             "duration_sec": 5.0, "unlocked": 1, "active_index": 1,
             "kicker": "Mechanism",
             "terminal_lines": [f"L:{left}", f"R:{right}",
                                "R:scout → hook → script → render → QA"]},
            {**base, "scene_type": "mechanism", "headline": "Receipts, not promises",
             "body": _body(example.get("explanation", "Real run, on screen."), 130),
             "narration": "Here are the receipts from the actual run.",
             "duration_sec": 6.0, "unlocked": 2, "active_index": 3,
             "kicker": "Proof", "terminal_lines": receipts,
             "receipt": _receipt(brief, strategy, topic)},
            {**base, "scene_type": "payoff", "headline": "The system wins",
             "body": _body(brief.get("learning_objective", topic), 120),
             "narration": "That is the difference a system makes. Save this.",
             "duration_sec": 4.0, "unlocked": 3, "kicker": "Payoff"},
            {**base, "scene_type": "cta", "headline": f"Comment {kw}",
             "body": f"I will DM you the free {topic} PDF. Follow @dataaimentor.",
             "narration": f"Comment {kw} and I will DM you the free {topic} PDF. Follow @dataaimentor for Data and AI learning.",
             "duration_sec": 5.0, "unlocked": 3, "kicker": "Your turn",
             "emphasis_words": [kw]},
        ]

    def generate(
        self,
        content_id: str,
        brief: dict[str, Any],
        strategy: dict[str, Any] | None = None,
        deep_mode: bool = False,
        keyword: str | None = None,
        motion_mode: bool = False,
    ) -> dict[str, Any]:
        """Build and validate a ReelSpec.

        deep_mode: >30s deep explainer. motion_mode: motion_tutorial archetype
        (kinetic hook -> before/after -> 3 numbered cards -> counter -> CTA,
        ~40-45s), modelled on high-comment tutorial reels: numbered fixes,
        terminal panels and a comment-keyword end card.
        """
        strategy = strategy or {}
        # Kill generic filler at the script boundary: a mock/fallback brief
        # or strategy gets topic-specific deterministic content instead of
        # stock sentences / the Python-generator example.
        brief, _brief_changed = sanitize_brief(brief)
        strategy, _strategy_changed = sanitize_strategy(strategy, brief)
        topic = brief["topic"]
        archetype = strategy.get("archetype", "concept_explanation")
        # Strong first scene (owner): curiosity/contrarian/pain hook,
        # never a generic topic title; keyword spoken+shown in first 3s.
        hook, _scored = pick_best_hook(topic, brief, strategy.get("hook") or "")
        example = brief.get("practical_example", {})
        mistakes = brief.get("common_mistakes", [])
        concepts = brief.get("key_concepts", [])
        refs = [r["url"] for r in brief.get("official_references", []) if r.get("url")]
        # Per-Reel keyword (18 Dec 2026): specific to this Reel, matching the caption
        # CTA and the PDF built for it in the pipeline. Page count is not known until
        # the PDF is built after QA, so the scene does not promise one.
        kw = keyword or derive_keyword(topic, hook, suggested_keyword_from(strategy, brief))

        if archetype == "system_vs":
            scenes = self._system_vs_scenes(brief, strategy, topic, hook, kw)
        elif motion_mode:
            # Preserve the scouted archetype so the renderer picks its
            # minimalist format (trap/list/screen/...); default tutorial.
            if archetype == "concept_explanation":
                archetype = "motion_tutorial"
            scenes = self._motion_scenes(brief, strategy, topic, hook, kw)
        elif deep_mode:
            scenes: list[dict[str, Any]] = [
                {
                    "scene_type": "hook",
                    "headline": _clip(hook, 52),
                    "body": f"Comment {kw} for the free PDF.",
                    "narration": f"{hook} Comment {kw} for the free PDF.",
                    "duration_sec": _speak_duration(
                        f"{hook} Comment {kw} for the free PDF.", 3.2),
                    "keyword": kw, "kicker": "Watch this",
                    "emphasis_words": _emphasis(hook),
                },
                {
                    "scene_type": "concept",
                    "headline": "Why Naive Pipelines Break",
                    "body": _body(brief["technical_explanation"], 220),
                    "narration": f"Here is the core problem. {brief['technical_explanation']}",
                    "duration_sec": 6.5,
                },
                {
                    "scene_type": "concept",
                    "headline": "3 Core Engineering Pillars",
                    "body": "Master these fundamentals before deploying to production:",
                    "pillars": concepts[:3],
                    "narration": (
                        "There are three key concepts to internalize: "
                        + ", ".join(concepts[:3])
                        + "."
                    ),
                    "duration_sec": 6.5,
                },
                {
                    "scene_type": "code",
                    "headline": "Production Implementation",
                    "body": example.get("explanation", "Concrete production pattern."),
                    "code": example.get("code", "# Example"),
                    "language": example.get("language", "python"),
                    "narration": (
                        f"Look at this implementation pattern. {example.get('explanation', '')} "
                        f"When executed, it produces {str(example.get('expected_output', 'clean validated output')).rstrip('.')}."
                    ),
                    "duration_sec": 7.5,
                },
                {
                    "scene_type": "comparison",
                    "headline": "Common Production Pitfall",
                    "body": mistakes[0] if mistakes else "Skipping input boundary validation.",
                    "narration": (
                        f"The most common mistake engineers make is: {mistakes[0]}"
                        if mistakes
                        else "Avoid skipping schema and boundary checks in production."
                    ),
                    "duration_sec": 5.5,
                },
                {
                    "scene_type": "takeaway",
                    "headline": "Production Checklist",
                    "body": brief["learning_objective"],
                    "pillars": [
                        brief["learning_objective"],
                        *brief.get("version_caveats", ["Verify against official docs."])[:2],
                    ],
                    "narration": f"Your key takeaway: {brief['learning_objective']}",
                    "duration_sec": 5.5,
                },
                {
                    "scene_type": "cta",
                    "headline": f"Comment {kw} for the PDF",
                    "body": f"Comment {kw} and get the free {topic} PDF in your DMs.",
                    "narration": f"Comment {kw} and I'll send you the free {topic} guide. Follow @dataaimentor for Data and AI learning.",
                    "duration_sec": 4.5,
                },
            ]
        else:
            scenes = [
                {
                    "scene_type": "hook",
                    "headline": _clip(hook, 52),
                    "body": f"Comment {kw} for the free PDF.",
                    "narration": f"{hook} Comment {kw} for the free PDF.",
                    "duration_sec": _speak_duration(
                        f"{hook} Comment {kw} for the free PDF.", 3.2),
                    "keyword": kw, "kicker": "Watch this",
                    "emphasis_words": _emphasis(hook),
                },
                {
                    "scene_type": "concept",
                    "headline": "Core Mechanics",
                    "body": _body(brief["technical_explanation"], 200),
                    "pillars": concepts[:2],
                    "narration": brief["technical_explanation"],
                    "duration_sec": 6.0,
                },
                {
                    "scene_type": "code",
                    "headline": "Practical Example",
                    "body": example.get("explanation", "Concrete implementation example."),
                    "code": example.get("code", "# Example"),
                    "language": example.get("language", "python"),
                    "narration": f"Here is how it looks in practice. {example.get('explanation', '')}",
                    "duration_sec": 6.0,
                },
                {
                    "scene_type": "takeaway",
                    "headline": "Avoid This Mistake" if mistakes else "Key Takeaway",
                    "body": mistakes[0] if mistakes else brief["learning_objective"],
                    "narration": f"Watch out for this pitfall: {mistakes[0]}" if mistakes else brief["learning_objective"],
                    "duration_sec": 4.5,
                },
                {
                    "scene_type": "cta",
                    "headline": f"Comment {kw} for the PDF",
                    "body": f"Comment {kw} and get the free {topic} PDF in your DMs.",
                    "narration": f"Comment {kw} and I'll send you the free {topic} guide. Follow @dataaimentor for Data and AI learning.",
                    "duration_sec": 3.5,
                },
            ]

        for scene in scenes:
            scene["narration"] = sentence_trim(scene.get("narration", ""), 600)
            scene["body"] = sentence_trim(scene.get("body", ""), 400)
            scene["headline"] = word_trim(scene.get("headline", ""), 90)
        # Loop-back sanitize/fill: empty/short bodies violate the reel
        # schema (minLength 5) and deterministically exhaust the
        # autonomous retry loop. Fill before validation, always.
        from content_platform.song_reel import sanitize_scene_bodies
        sanitize_scene_bodies({"scenes": scenes, "topic": topic}, topic)
        # By construction at generation: 816px layout band + outro CTA.
        from content_platform.core.autonomous_loop import (
            ensure_opening_cta, ensure_outro_cta, shrink_repair_spec)
        _spec = {"scenes": scenes, "keyword": kw, "topic": topic,
                 "hook": hook}
        shrink_repair_spec(_spec, 1)
        ensure_opening_cta(_spec, kw)
        ensure_outro_cta(_spec, kw)
        scenes = _spec["scenes"]
        voiceover = " ".join(s["narration"] for s in scenes)
        spec: dict[str, Any] = {
            "content_id": content_id,
            "topic": topic,
            "archetype": archetype,
            "difficulty": brief.get("difficulty", "intermediate"),
            "learning_objective": brief["learning_objective"],
            "hook": hook,
            "scenes": scenes,
            "cta": "Save this breakdown and follow @dataaimentor.",
            "voiceover_script": voiceover,
            "references": refs,
        }
        self.state.validate(spec, self.SCHEMA_FILE)
        return spec
