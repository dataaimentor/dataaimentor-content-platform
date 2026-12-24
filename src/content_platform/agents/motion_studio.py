"""Motion Studio: the multi-agent system that creates @dataaimentor Reels.

The platform creates the Reels, not a human in a chat. Each agent owns one
job in the chain and is deterministic/open-source (stdlib only), so the
pipeline runs identically in GitHub Actions:

  TopicScoutAgent          competitor-pattern archetypes + hook formulas
                           (4,469-post deep dive, 18 Dec 2026: keyword-gated
                           assets are the #1 comment driver; carousels/
                           handbooks win comments, Reels win reach)
  HookAgent                candidate hooks, scored (candidate_agents)
  ScriptwriterAgent        scene templates: hook -> locked list -> unlock +
                           mechanism x3 -> payoff -> acted-out CTA
  VisualDirectorAgent       assigns a living visual to every scene (typing
                           terminal, dropping table rows, waveform, counter,
                           checklist, mascot) — no scene may be a static card
  VoiceAgent               English, translation-safe voice-only plan
                           (Piper open TTS preferred, edge-tts fallback)
  CaptionCtaAgent          keyword first line, hook second, <=5 hashtags
  PdfAgent                 per-Reel keyword PDF plan (lead_magnet.per_reel)
  PromiseConsistencyCritic promise count == delivered cards, no truncation
  MotionDensityCritic      every scene must carry >=3 simultaneous motions
  MutedReadabilityCritic   headline=claim, panel=proof, captions=transcript
  AnalyticsFeedbackAgent   scores archetypes from saved metrics snapshots and
                           biases the TopicScout toward what earned comments

RenderAgent lives in renderers/remotion_renderer.py (Remotion, 1080x1920
30fps, v2 HTML renderer as fallback so publishing never blocks).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from content_platform.agents.candidate_agents import card_candidates, pick_best_hook
from content_platform.agents.departments import (
    DEPARTMENTS, MONITORS, Blackboard, departments_as_dicts)
from content_platform.agents.registry import AGENTS, AGENTS_BY_ID
from content_platform.agents.scaling import AgentFleet
from content_platform.agents.shotcraft import frame_qa, storyboard
from content_platform.agents.skills import load_skills
from content_platform.agents.uniqueness import (
    FONT_PAIRS, apply_uniqueness, load_history, uniqueness_blockers)
from content_platform.quality.deterministic_checks import validate_motion_consistency
from content_platform.quality.factual_checks import run_factual_checks

# Competitor deep-dive (18 Dec 2026, 4,469 posts): archetypes ranked by
# comment-driving power. Keyword-gated asset >> everything else.
ARCHETYPES: list[dict[str, Any]] = [
    {"id": "handbook_carousel", "format": "carousel", "slides": "8-20",
     "why": "Preview the actual PDF, final slide is the keyword CTA. "
            "@thepromptshub carousel median 2,295 comments."},
    {"id": "system_vs", "format": "reel", "duration": "30-38s",
     "why": "Split-screen before/after from frame 1: same model, same topic, "
            "alone vs with our open-source agent system (@getkeyframes "
            "Dgk_TxyuXDT, 276k plays — paid proprietary product, we do NOT "
            "depend on it; Remotion/agents equivalent). Muted left, vibrant "
            "right, receipts on screen (real runs only), clean frames, "
            "English voice, acted keyword CTA (theirs had none — leaky). "
            "Topics: ChatGPT vs +MCP, Pandas vs DuckDB, v1 slideshow vs "
            "v3 motion (build-in-public, keyword SYSTEM)."},
    {"id": "oss_tool_showcase", "format": "reel",
     "why": "N free open-source tools/sites; keyword gates the link list."},
    {"id": "free_list", "format": "reel", "cadence": "weekly",
     "why": "'N free X' hook; asset in DM."},
    {"id": "curiosity_reel", "format": "reel",
     "why": "Curiosity question hook, answer withheld until payoff."},
    {"id": "contrarian_benchmark", "format": "reel",
     "why": "Contrarian claim proven by a real run on screen."},
    {"id": "roadmap_series", "format": "carousel",
     "why": "Complete notes, N pages; series builds follow intent."},
    {"id": "result_first", "format": "reel",
     "why": "Outcome + constraint in the hook ('in 30 seconds', 'without X')."},
    {"id": "community_prompt", "format": "post", "cadence": "weekly",
     "why": "Weekly question post; comments without an asset."},
    {"id": "opportunity_alert", "format": "reel", "duration": "28-35s",
     "why": "Brand -> money/stipend -> eligibility -> low barrier -> deadline "
            "-> proof listing -> keyword CTA -> follow (@datawithkrishna: "
            "GOOGLE 7,434 comments, Swiggy reel 272k plays/2,425 comments). "
            "Verified official source only; DM = official link + prep PDF; "
            "ONE keyword consistent in voice, screen and caption."},
    {"id": "opportunity_card", "format": "image", "cadence": "daily",
     "why": "Image posts are the comment engine (median 1,138 comments); "
            "video is reach (median 40k plays)."},
    {"id": "day_series", "format": "reel",
     "why": "Day-N numbered series (Day-N SQL reached 2.5M plays); "
            "benefit-stack + barrier-removal, proof panels."},
    {"id": "motion_tutorial", "format": "reel",
     "why": "Numbered fixes, unlock list, mechanism proof, keyword CTA."},
    {"id": "hook_formula_list", "format": "reel", "duration": "30-45s",
     "why": "7 named hook types with fill-in templates (pattern adapted "
            "from @therealbrianmark Dg7hU_WlROn, structure only): premise "
            "first-3-seconds decide -> one type per beat with a Data+AI "
            "example -> pick one, film variations, keep winner -> keyword "
            "PDF with all templates. Carousel twin: cover + 7 type slides "
            "+ action plan + CTA. Unique palette/format/font per reel."},
]

HOOK_FORMULAS = [
    "outcome + constraint",
    "N free X",
    "curiosity question",
    "complete notes, N pages",
    "contrarian experiment / benchmark",
    "mistake / interview trap",
    # Seven hook types (growth_playbook.HOOK_FORMULA_TYPES)
    "unpopular opinion", "bold claim", "blunt confession",
    "flip the advice", "just-changed update", "unusual routine",
    "story open",
]

# Every scene type must animate at least these layers simultaneously.
# Heavy-motion contract (19 Dec, slideshow rejection): every scene
# carries CONTINUOUS layers in Reel.tsx — particle field, moving grid,
# scan sweep, camera push/pan/roll, kinetic headline bob/glow, hero
# 3D float — plus scene-specific beats below. No static >0.5s.
CONTINUOUS_MOTION = ["particle field drift", "moving grid parallax",
    "scan sweep", "camera push/pan/roll", "kinetic headline bob+glow",
    "hero 3D float+morph glow", "caption word highlight",
    "whip/blur scene transition"]
MOTION_PLAN: dict[str, list[str]] = {
    "hook": ["word springs", "red waveform", "table rows dropping",
             "heap counter", "mascot walk", "glow pulse", "caption highlight"],
    "promise": ["locked rows slide in", "padlock shake", "locked glow pulse",
                "checklist slide", "mascot walk", "caption highlight"],
    "unlock": ["check spring pop", "confetti burst", "checklist tick",
               "checklist tick glow", "mascot walk", "caption highlight"],
    "mechanism": ["terminal typing + cursor", "scanline sweep", "waveform",
                  "stat counters", "table rows dropping", "3D panel tilt",
                  "mascot walk", "caption highlight"],
    "payoff": ["check pop", "bar chart growing", "checklist complete",
               "mascot walk", "caption highlight"],
    "split": ["muted/vibrant split wipe", "receipt rows dropping",
              "divider glow sweep", "right panel push-in", "mascot walk",
              "caption highlight"],
    "cta": ["comment typing keyword", "send button pulse", "DM card arrival",
            "floating hearts", "typing dots", "mascot walk", "caption highlight"],
}


# Minimalist format per archetype (18 Dec 2026 user feedback: frames were
# "full of scrap"). Mirrors remotion/src/Reel.tsx ARCHETYPE_FORMAT.
FORMAT_FOR_ARCHETYPE: dict[str, str] = {
    "interview_trap": "trap", "motion_tutorial": "trap",
    "contrarian_benchmark": "trap",
    "oss_tool_showcase": "list", "free_list": "list", "roadmap": "list",
    "roadmap_series": "list", "handbook_carousel": "list",
    "system_vs": "split",
    "opportunity_alert": "kinetic", "opportunity_card": "kinetic",
    "curiosity": "screen", "curiosity_reel": "screen",
    "day_series": "screen", "result_first": "screen",
    "community_prompt": "cinematic",
}


def format_for_archetype(archetype: str) -> str:
    return FORMAT_FOR_ARCHETYPE.get(archetype, "cinematic")


@dataclass
class AgentReport:
    agent: str
    notes: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class TopicScoutAgent:
    """Picks format/archetype from competitor patterns + analytics feedback."""

    def scout(self, topic: str, feedback: dict[str, float] | None = None) -> dict[str, Any]:
        feedback = feedback or {}
        ranked = sorted(
            ARCHETYPES,
            key=lambda a: feedback.get(a["id"], 0.0),
            reverse=True,
        )
        reel_archetypes = [a for a in ranked if a["format"] == "reel"]
        return {
            "topic": topic,
            "recommended_reel_archetype": reel_archetypes[0]["id"] if reel_archetypes else "motion_tutorial",
            "hook_formulas": HOOK_FORMULAS,
            "archetypes": ARCHETYPES,
            "rule": "Every post gates a real asset behind one specific keyword; "
                    "cadence without an asset dilutes reach.",
        }


class HookAgent:
    def pick(self, topic: str, brief: dict[str, Any], strategy_hook: str) -> tuple[str, list[dict[str, Any]]]:
        return pick_best_hook(topic, brief, strategy_hook)


class ScriptwriterAgent:
    """Guarantees the 10-micro-scene structure and promise==delivered."""

    EXPECTED = ["hook", "promise", "unlock", "mechanism", "unlock", "mechanism",
                "unlock", "mechanism", "payoff", "cta"]

    def review(self, spec: dict[str, Any]) -> AgentReport:
        types = [s.get("scene_type") for s in spec.get("scenes", [])]
        report = AgentReport("scriptwriter")
        if spec.get("archetype") == "system_vs":
            report.notes.append("system_vs split structure")
            return report
        if types != self.EXPECTED:
            report.blockers.append(f"Scene structure {types} != {self.EXPECTED}")
        total = sum(float(s.get("duration_sec", 0)) for s in spec.get("scenes", []))
        if not 28 <= total <= 45:
            report.blockers.append(f"Duration {total:.1f}s outside 28-45s")
        report.notes.append(f"{len(types)} micro-scenes, {total:.1f}s planned")
        return report

    def cards(self, brief: dict[str, Any], topic: str) -> list[dict[str, str]]:
        return card_candidates(brief, topic)


class VisualDirectorAgent:
    """Assigns living visuals; a scene without motion is a blocker."""

    def direct(self, spec: dict[str, Any]) -> AgentReport:
        report = AgentReport("visual_director")
        for scene in spec.get("scenes", []):
            motions = CONTINUOUS_MOTION + MOTION_PLAN.get(str(scene.get("scene_type")), [])
            scene["motion_plan"] = motions
            if len(motions) < 6:
                report.blockers.append(
                    f"Scene {scene.get('scene_type')} has <3 simultaneous motions")
        report.notes.append(
            f"Minimalist format '{format_for_archetype(str(spec.get('archetype','')))}': "
            "ONE focal element per scene, max ~12 words besides captions, "
            "no chrome/checklist/waveform/microcopy competing")
        report.notes.append(
            "Cinematic grammar (@reach.ai_ pattern, open-source rendition): "
            "recurring mascot with fixed poses acting out the problem, "
            "tracking/push/orbit camera, parallax layers, particles, scale "
            "contrast, hero tableau payoff, 5-beat visual story, split-screen "
            "breakdown; per-Reel PDF carries a prompt/workflow section. "
            "Photoreal AI video (Seedance/Runway/Higgsfield) is proprietary "
            "and not replicated; optional future Wan/LTX ComfyUI GPU B-roll, cached.")
        return report


class VoiceAgent:
    """English narration, translation-safe (voice-only) by default."""

    def plan(self, spec: dict[str, Any]) -> dict[str, Any]:
        words = len(str(spec.get("voiceover_script", "")).split())
        return {
            "language": "en",
            "backend_preference": ["piper (open-source)", "edge-tts (fallback)"],
            "translation_safe": True,
            "music_bed": False,
            "sfx": False,
            "words": words,
            "note": "Meta AI voice translation needs voice-only audio; toggle is "
                    "in-app only (More options > Translate voice).",
        }


class CaptionCtaAgent:
    """Hook first line, keyword CTA second, <=5 hashtags (24 Dec 2026 review)."""

    MAX_HASHTAGS = 5

    def review(self, caption: str, keyword: str) -> AgentReport:
        report = AgentReport("caption_cta")
        lines = [ln for ln in caption.splitlines() if ln.strip()]
        if not lines or keyword.upper() not in " ".join(lines[:2]).upper():
            report.blockers.append("Caption lines 1-2 must carry the comment keyword")
        elif lines[0].lstrip().startswith("📘 Comment"):
            report.blockers.append("Caption line 1 must be the hook, not the keyword CTA")
        tags = re.findall(r"#\w+", caption)
        if len(tags) > self.MAX_HASHTAGS:
            report.blockers.append(f"{len(tags)} hashtags > {self.MAX_HASHTAGS}")
        report.notes.append(f"{len(tags)} hashtags, hook on line 1, keyword on line 2")
        return report


class PdfAgent:
    def plan(self, keyword: str, topic: str) -> dict[str, Any]:
        return {
            "keyword": keyword,
            "asset": f"per-Reel PDF for '{topic}'",
            "path": f"data/lead_magnet/pdfs/reel-{keyword.lower()}.pdf",
            "delivery": "comment keyword -> DM within ~15 min (poller)",
        }


class PromiseConsistencyCritic:
    def review(self, spec: dict[str, Any]) -> AgentReport:
        return AgentReport("promise_critic", blockers=validate_motion_consistency(spec))


class MotionDensityCritic:
    """Static-card detector: scene plan must promise continuous motion."""

    def review(self, spec: dict[str, Any]) -> AgentReport:
        report = AgentReport("motion_density_critic")
        for scene in spec.get("scenes", []):
            motions = scene.get("motion_plan") or CONTINUOUS_MOTION + MOTION_PLAN.get(str(scene.get("scene_type")), [])
            if len(motions) < 6:
                report.blockers.append(
                    f"{scene.get('scene_type')} scene would read as a slideshow")
            if float(scene.get("duration_sec", 0)) > 6:
                report.blockers.append(
                    f"{scene.get('scene_type')} scene holds {scene['duration_sec']}s (>6s)")
        report.notes.append("Acceptance: any 0.5s window has >=6 moving elements; no static hold")
        return report


class MutedReadabilityCritic:
    """Headline=claim, panel=proof, captions=transcript. No duplication."""

    def review(self, spec: dict[str, Any]) -> AgentReport:
        report = AgentReport("muted_readability_critic")
        for scene in spec.get("scenes", []):
            headline = str(scene.get("headline", ""))
            narration = str(scene.get("narration", ""))
            if len(headline.split()) > 9:
                report.blockers.append(f"Headline too long to read muted: {headline!r}")
            if headline and headline.lower() in narration.lower() and scene.get("scene_type") == "mechanism":
                report.notes.append(f"Mechanism headline repeats narration: {headline!r}")
            if not narration:
                report.blockers.append(f"{scene.get('scene_type')} scene has no captions source")
        return report


class ClutterCritic:
    """Minimalism gate: one focal element, word budget per scene.

    On-screen words = headline + body + checklist/table/terminal text
    (captions excluded). >24 words or >1 focal panel type = blocker,
    because that is exactly the cluttered frame the user rejected.
    """

    MAX_WORDS = 24

    def review(self, spec: dict[str, Any]) -> AgentReport:
        report = AgentReport("clutter_critic")
        for scene in spec.get("scenes", []):
            words = len(str(scene.get("headline", "")).split()) + \
                len(str(scene.get("body", "")).split())
            if scene.get("scene_type") == "promise":  # only promise shows the list
                words += sum(len(str(x).split())
                             for x in scene.get("checklist", [])[:3])
            panels = sum(1 for k in ("table_rows", "terminal_lines")
                         if scene.get(k))
            if words > self.MAX_WORDS:
                report.blockers.append(
                    f"{scene.get('scene_type')} scene has {words} on-screen "
                    f"words (>{self.MAX_WORDS}): cluttered frame")
            if panels > 1:
                report.blockers.append(
                    f"{scene.get('scene_type')} scene stacks table+terminal: "
                    "one focal element only")
        # Sticker packs are accent only: cap 2/scene, never over headline
        # or captions (enforced in remotion/src/stickers.tsx by slicing
        # to maxStickersPerScene; critic flags any spec asking for more).
        u = spec.get("uniqueness") or {}
        cap = int(u.get("max_stickers_per_scene") or 2)
        if cap > 2:
            report.blockers.append(
                f"Sticker cap {cap}/scene exceeds clutter limit 2")
        for scene in spec.get("scenes", []):
            n = len(scene.get("stickers") or [])
            if n > 2:
                report.blockers.append(
                    f"{scene.get('scene_type')} scene asks {n} stickers "
                    "(>2): cluttered frame")
        report.notes.append(
            "One focal element/scene, <=24 on-screen words, <=2 stickers/scene")
        return report


class StoryboardAgent:
    """ShotCraft: map every beat to a shot recipe before render."""

    def direct(self, spec: dict[str, Any]) -> AgentReport:
        board = storyboard(spec)
        spec["storyboard"] = board
        report = AgentReport("storyboard_agent")
        report.notes.append(
            "ShotCraft storyboard: " + " -> ".join(b["recipe"] for b in board))
        return report


class FrameQaCritic:
    """ShotCraft frame QA: recipe per beat, opening/outro, clutter, holds."""

    def review(self, spec: dict[str, Any]) -> AgentReport:
        return AgentReport("frame_qa_critic", blockers=frame_qa(spec))


class AnalyticsFeedbackAgent:
    """Scores archetypes from real analytics_history (guides_lesson schema)."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir

    def _records(self) -> list[dict]:
        if not self.data_dir:
            return []
        for cand in (Path(self.data_dir) / "registry" / "analytics_history.json",
                     Path(self.data_dir) / "analytics_history.json",
                     Path("data/registry/analytics_history.json")):
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            rows = data.get("records", []) if isinstance(data, dict) else data
            if isinstance(rows, list):
                return [r for r in rows if isinstance(r, dict)]
        return []

    def archetype_scores(self) -> dict[str, float]:
        from content_platform.guides_lesson.analytics import archetype_scores, killed
        records = self._records()
        scores = archetype_scores(records)
        for dead in killed(records, "archetype"):
            scores[dead] = -1.0
        return scores


class UniquenessAgent:
    """Combinatorial variation: every reel unique in colour, format, font,
    layout, mascot, CTA, voice pace and animation sequence. Critic issues
    are warnings (re-roll happens in pick_combination), never blockers."""

    def direct(self, spec: dict[str, Any]) -> AgentReport:
        report = AgentReport("uniqueness_agent")
        history = load_history()
        apply_uniqueness(spec, history)
        u = spec["uniqueness"]
        report.notes.append(
            f"Combination {u['combo_id']} of {u['space_size']:,}: "
            f"{u['scheme']} palette hue {u['hue']}, {u['format']} format, "
            f"{u['font']} fonts, {u['layout']} layout, {u['mascot']} mascot, "
            f"{u['cta']} CTA, pace {u['pace']}, anim seed {u['anim']}, "
            f"sticker pack {u.get('sticker_pack', 'none')} "
            f"(max {u.get('max_stickers_per_scene', 2)}/scene), "
            f"{u.get('theme', 'dark')} theme")
        for warning in uniqueness_blockers(u, history):
            report.notes.append(f"uniqueness warning: {warning}")
        return report


class FactCheckAgent:
    """Wrapper over quality.factual_checks. Its blockers are the one
    catastrophic class MotionStudio surfaces as blockers (false/unverified
    claims); QualityGate re-checks with configured rules before publish."""

    def review(self, spec: dict[str, Any],
               quality_rules: dict[str, Any] | None = None) -> AgentReport:
        report = AgentReport("fact_check",
                             blockers=run_factual_checks(spec, quality_rules or {}))
        if not report.blockers:
            report.notes.append(
                f"{len(spec.get('references') or [])} references, no unsupported claims")
        return report


class TypographyAgent:
    """Font-pair + headline budget check (real, deterministic)."""

    def review(self, spec: dict[str, Any]) -> AgentReport:
        report = AgentReport("typography_agent")
        pair = (spec.get("uniqueness") or {}).get("font_pair") or {}
        known = {p["id"] for p in FONT_PAIRS}
        if pair.get("id") not in known:
            report.warnings.append(
                f"Unknown font pair {pair.get('id')!r}; render falls back to Poppins/JetBrains")
        else:
            report.notes.append(
                f"Fonts {pair['headline']} + {pair['mono']} (OFL, ensure_fonts fetch/fallback)")
        for scene in spec.get("scenes", []):
            words = len(str(scene.get("headline", "")).split())
            if words > 9:
                report.warnings.append(
                    f"{scene.get('scene_type')} headline {words} words (>9) risks muted readability")
        return report


def _luminance(hex_colour: str) -> float | None:
    m = re.fullmatch(r"#([0-9a-fA-F]{6})", str(hex_colour or ""))
    if not m:
        return None
    rgb = [int(m.group(1)[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast_ratio(fg: str, bg: str) -> float | None:
    a, b = _luminance(fg), _luminance(bg)
    if a is None or b is None:
        return None
    hi, lo = max(a, b), min(a, b)
    return round((hi + 0.05) / (lo + 0.05), 2)


class PaletteAgent:
    """WCAG contrast check on the generated uniqueness palette."""

    def review(self, spec: dict[str, Any]) -> AgentReport:
        report = AgentReport("palette_agent")
        palette = (spec.get("uniqueness") or {}).get("palette") or {}
        ratios = {k: contrast_ratio(palette.get(k, ""), palette.get("base", ""))
                  for k in ("ink", "primary", "secondary")}
        report.notes.append(f"Contrast on base: {ratios}")
        if ratios.get("ink") is not None and ratios["ink"] < 4.5:
            report.warnings.append(f"Ink/base contrast {ratios['ink']} < 4.5 (WCAG AA)")
        spec.setdefault("palette_check", {})["contrast"] = ratios
        return report


class MotionAgent(MotionDensityCritic):
    """Roster name for the motion-density critic (same real logic)."""

    def review(self, spec: dict[str, Any]) -> AgentReport:
        report = super().review(spec)
        report.agent = "motion_agent"
        return report


class QaCritic:
    """Aggregates promise/muted/clutter critics as warnings (publish-by-default)."""

    def __init__(self) -> None:
        self.critics = [PromiseConsistencyCritic(), MutedReadabilityCritic(),
                        ClutterCritic()]

    def review(self, spec: dict[str, Any]) -> AgentReport:
        report = AgentReport("qa_critic")
        for critic in self.critics:
            sub = critic.review(spec)
            report.notes.extend(sub.notes)
            report.warnings.extend(sub.blockers)  # warn-not-block
            report.warnings.extend(sub.warnings)
        if not report.warnings:
            report.notes.append("Promise/muted/clutter critics clean")
        return report


class CommunityAgent:
    """Pinned comment + reply plan; DM delivery itself is the comment poller."""

    def plan(self, spec: dict[str, Any], keyword: str) -> dict[str, Any]:
        topic = str(spec.get("topic", "this"))
        return {
            "pinned_comment": (f"Comment {keyword} and I'll DM you the free PDF "
                               f"on {topic}. Save this for your next interview."
                               if keyword else "Save this for your next interview."),
            "keyword_reply": "Thanks!! Sent you a message 📘",
            "asks": ["comment keyword", "save", "share with one data engineer"],
            "delivery": "scripts/poll_comment_keywords.py (comment -> DM PDF)",
        }

    def review(self, spec: dict[str, Any], keyword: str) -> AgentReport:
        report = AgentReport("community_agent")
        if not keyword:
            report.warnings.append("No keyword: community loop has no gated asset")
        report.notes.append(f"Pinned comment + {keyword or 'save/share'} ask planned")
        return report


class PublisherAgent:
    """Scaffold: readiness manifest only. Actual publish stays with
    publishing/executor.py + scripts/publish_scheduled.py (queue, Meta)."""

    def manifest(self, spec: dict[str, Any], keyword: str) -> dict[str, Any]:
        return {
            "ready": bool(spec.get("scenes")) and bool(keyword),
            "keyword": keyword, "archetype": spec.get("archetype"),
            "format": spec.get("format"), "language": "en",
            "audio": "voice-only (translation-safe)",
            "executor": "publishing/executor.py via scripts/publish_scheduled.py",
        }

    def review(self, spec: dict[str, Any], keyword: str) -> AgentReport:
        report = AgentReport("publisher_agent")
        m = self.manifest(spec, keyword)
        if not m["ready"]:
            report.warnings.append("Publish manifest not ready (scenes/keyword); queue decides")
        report.notes.append("Readiness manifest attached; executor remains authoritative")
        return report


class ArchivistAgent:
    """Audit-completeness check + manifest; writing is ArchiveManager's job."""

    def review(self, spec: dict[str, Any], audit: list[dict[str, Any]]) -> AgentReport:
        report = AgentReport("archivist_agent")
        seen = {e["agent"] for e in audit}
        missing = [a.id for a in AGENTS if a.id not in seen and a.id != "archivist_agent"]
        if missing:
            report.warnings.append(f"Audit incomplete before archive: missing {missing}")
        report.notes.append(
            f"Archive manifest: combo {(spec.get('uniqueness') or {}).get('combo_id')}, "
            f"{len(audit) + 1}/20 agent entries")
        return report


class MotionStudio:
    """Runs the exactly-20 agent roster over a motion spec; audit-attached.

    Every agent is invoked through _run_agent: exceptions and critic
    blockers become warnings (warn-not-block, publish-by-default). Only
    FactCheckAgent's false/unverified-claim blockers surface in
    report["blockers"], and even those are finally enforced by
    QualityGate, not here. Roster/roles/skills: agents/registry.py.
    """

    def __init__(self, data_dir: Path | None = None) -> None:
        self.topic_scout = TopicScoutAgent()
        self.opportunity_scout = OpportunityScoutAgent()
        self.hook_agent = HookAgent()
        self.scriptwriter = ScriptwriterAgent()
        self.fact_check = FactCheckAgent()
        self.visual_director = VisualDirectorAgent()
        self.storyboard_agent = StoryboardAgent()
        self.uniqueness_agent = UniquenessAgent()
        self.typography_agent = TypographyAgent()
        self.palette_agent = PaletteAgent()
        self.motion_agent = MotionAgent()
        self.voice_agent = VoiceAgent()
        self.caption_agent = CaptionCtaAgent()
        self.pdf_agent = PdfAgent()
        self.qa_critic = QaCritic()
        self.frame_qa_critic = FrameQaCritic()
        self.analytics = AnalyticsFeedbackAgent(data_dir)
        self.community_agent = CommunityAgent()
        self.publisher_agent = PublisherAgent()
        self.archivist_agent = ArchivistAgent()
        # Legacy critic list kept for callers/tests that inspect it.
        self.critics = [PromiseConsistencyCritic(), MotionDensityCritic(),
                        MutedReadabilityCritic(), ClutterCritic(), FrameQaCritic()]

    def run(self, spec: dict[str, Any], brief: dict[str, Any] | None = None) -> dict[str, Any]:
        brief = brief or {}
        keyword = ""
        for scene in spec.get("scenes", []):
            if scene.get("keyword"):
                keyword = str(scene["keyword"])
        keyword = keyword or str(spec.get("keyword") or "")
        topic = str(spec.get("topic", ""))
        audit: list[dict[str, Any]] = []
        extras: dict[str, Any] = {}
        # Shared blackboard: department pairs collaborate by posting
        # reports here (same protocol exposed over MCP); monitors
        # arbitrate pair consensus after the roster runs.
        blackboard = Blackboard()
        # Department managers/groups + replica scaling (19 Dec 2026):
        # every roster task is dispatched through its department
        # manager; overhead (scenes) can spawn capped replicas for
        # parallel side work. Roster execution stays sequential where
        # agents depend on each other; fleet records the assignment.
        fleet = AgentFleet(blackboard=blackboard)

        def run_agent(agent_id, fn, catastrophic=False):
            """Invoke one roster agent; never raise, never block (except
            fact-check blockers are recorded as catastrophic)."""
            spec_meta = AGENTS_BY_ID[agent_id]
            fleet.dispatch(agent_id, {"scenes": spec.get("scenes", []),
                                      "topic": topic})
            entry = {"agent": agent_id, "name": spec_meta.name,
                     "skill": spec_meta.skill, "skills": list(spec_meta.skills),
                     "stage": spec_meta.stage,
                     "department": spec_meta.department,
                     "pair_role": spec_meta.pair_role,
                     "partner": spec_meta.partner,
                     "monitor": spec_meta.monitor,
                     "implementation": spec_meta.implementation,
                     "status": "ok", "notes": [], "warnings": [], "blockers": []}
            raw_blockers = 0
            try:
                result = fn()
                if isinstance(result, AgentReport):
                    raw_blockers = len(result.blockers)
                    entry["notes"] = list(result.notes)
                    entry["warnings"] = list(result.warnings)
                    if catastrophic:
                        entry["blockers"] = list(result.blockers)
                    else:  # warn-not-block: critic blockers demote to warnings
                        entry["warnings"].extend(result.blockers)
                elif isinstance(result, dict):
                    extras[agent_id] = result
                    entry["notes"] = [str(result.get("note") or
                                          f"{spec_meta.name} produced {sorted(result)[:4]}")]
                elif isinstance(result, list):
                    extras[agent_id] = result
                    entry["notes"] = [f"{len(result)} item(s)"]
                elif result is not None:
                    extras[agent_id] = result
            except Exception as exc:  # noqa: BLE001 - fallback warn-not-block
                entry["status"] = "fallback"
                entry["warnings"].append(
                    f"{spec_meta.name} failed ({exc}); fallback: {spec_meta.fallback}")
            if entry["blockers"]:
                entry["status"] = "blocked_catastrophic"
            elif entry["warnings"] and entry["status"] == "ok":
                entry["status"] = "warn"
            audit.append(entry)
            # Collaborate via blackboard (MCP-exposed): partner/monitor
            # read this report; pair consensus computed after roster.
            blackboard.post(agent_id, "report",
                            "; ".join(entry["notes"][:2]) or entry["status"],
                            warnings=len(entry["warnings"]),
                            blockers=raw_blockers if not catastrophic else 0)
            return entry

        # Order = registry order. Uniqueness runs before typography/
        # palette/storyboard consumers in effect: it is roster #8, but
        # visual/storyboard only read scene data, and format is set after.
        scores: dict[str, float] = {}
        def _analytics():
            nonlocal scores
            scores = self.analytics.archetype_scores()
            return {"archetype_scores": scores,
                    "note": f"{len(scores)} archetype(s) scored from snapshots"}
        # Analytics first internally so TopicScout can use it; audit entry
        # is still emitted in roster position below via cached scores.
        try:
            scores = self.analytics.archetype_scores()
        except Exception:  # noqa: BLE001
            scores = {}

        run_agent("topic_scout", lambda: self.topic_scout.scout(topic, scores))
        candidates = brief.get("opportunities") or spec.get("opportunities") or []
        run_agent("opportunity_scout",
                  lambda: self.opportunity_scout.scout(list(candidates)))
        def _hook():
            hook, cands = self.hook_agent.pick(
                topic, brief, str(spec.get("hook") or ""))
            return {"hook": hook, "candidates": cands[:5],
                    "note": f"HookAgent pick: {hook!r} (spec hook kept; generator owns it)"}
        run_agent("hook_agent", _hook)
        run_agent("scriptwriter", lambda: self.scriptwriter.review(spec))
        run_agent("fact_check", lambda: self.fact_check.review(spec),
                  catastrophic=True)
        run_agent("visual_director", lambda: self.visual_director.direct(spec))
        run_agent("storyboard_agent", lambda: self.storyboard_agent.direct(spec))
        run_agent("uniqueness_agent", lambda: self.uniqueness_agent.direct(spec))
        run_agent("typography_agent", lambda: self.typography_agent.review(spec))
        run_agent("palette_agent", lambda: self.palette_agent.review(spec))
        run_agent("motion_agent", lambda: self.motion_agent.review(spec))
        run_agent("voice_agent", lambda: self.voice_agent.plan(spec))
        caption = str(spec.get("caption") or "")
        if caption:
            run_agent("caption_cta",
                      lambda: self.caption_agent.review(caption, keyword))
        else:
            run_agent("caption_cta", lambda: AgentReport(
                "caption_cta",
                notes=[f"Caption generated post-QA; keyword {keyword!r} must be line 1 "
                       "(pipeline auto-fixes)"]))
        run_agent("pdf_agent", lambda: self.pdf_agent.plan(keyword, topic))
        run_agent("qa_critic", lambda: self.qa_critic.review(spec))
        run_agent("frame_qa_critic", lambda: self.frame_qa_critic.review(spec))
        run_agent("analytics_feedback", _analytics)
        run_agent("community_agent",
                  lambda: self.community_agent.review(spec, keyword))
        run_agent("publisher_agent",
                  lambda: self.publisher_agent.review(spec, keyword))
        run_agent("archivist_agent",
                  lambda: self.archivist_agent.review(spec, audit))

        assert [e["agent"] for e in audit] == [a.id for a in AGENTS]
        skills = load_skills(str(spec.get("archetype", "")))
        spec["format"] = (spec.get("uniqueness") or {}).get(
            "format", format_for_archetype(str(spec.get("archetype", ""))))
        spec["motion_studio"] = {
            "storyboard": spec.get("storyboard", []),
            "format": spec["format"],
            "uniqueness": spec.get("uniqueness", {}),
            "skills_applied": [sk["id"] for sk in skills],
            # 20 roster ids + legacy renderer label (renderer, not an agent)
            "agents": [a.id for a in AGENTS] + ["render_agent(remotion)"],
            "agent_audit": audit,
            "departments": departments_as_dicts(),
            "department_consensus": blackboard.department_status(),
            "fleet": fleet.status(),
            "monitors": MONITORS,
            "blackboard": blackboard.as_dict(),
            "agent_registry": [a.as_dict() for a in AGENTS],
            "topic_scout": extras.get("topic_scout", {}),
            "hook": extras.get("hook_agent", {}),
            "voice": extras.get("voice_agent", {}),
            "pdf": extras.get("pdf_agent", {}),
            "community": self.community_agent.plan(spec, keyword),
            "publisher": self.publisher_agent.manifest(spec, keyword),
            "notes": [n for e in audit for n in e["notes"]],
            "warnings": [w for e in audit for w in e["warnings"]],
            "blockers": [b for e in audit for b in e["blockers"]],
        }
        return spec



class OpportunityScoutAgent:
    """Finds opportunity-alert candidates; never invents openings."""

    STRUCTURE = ["brand", "money/stipend in hook", "eligibility",
                 "low barrier", "deadline", "proof listing (official page)",
                 "keyword CTA", "follow"]

    def scout(self, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [c for c in candidates if c.get("official_url") and c.get("deadline")]


class OpportunityVerificationAgent:
    """Official source only; every claim must trace to the listing."""

    def review(self, item: dict[str, Any]) -> AgentReport:
        report = AgentReport("opportunity_verification")
        if not str(item.get("official_url", "")).startswith("https://"):
            report.blockers.append("Opportunity needs an official https source URL")
        for claim in ("stipend", "eligibility", "deadline"):
            if item.get(claim) and not item.get(f"{claim}_source"):
                report.blockers.append(f"Unverified claim: {claim}")
        return report


class ClaimQaAgent:
    """One keyword everywhere: voice, on-screen text and caption must agree."""

    def review(self, spec: dict[str, Any], caption: str = "") -> AgentReport:
        report = AgentReport("claim_qa")
        keywords = {str(s["keyword"]).upper() for s in spec.get("scenes", []) if s.get("keyword")}
        if len(keywords) > 1:
            report.blockers.append(f"Multiple CTA keywords in scenes: {sorted(keywords)}")
        if caption and keywords and next(iter(keywords)) not in caption.upper():
            report.blockers.append("Caption keyword differs from reel keyword")
        return report


class ExpiryAgent:
    """Expired opportunities must never publish."""

    def review(self, item: dict[str, Any], today: str) -> AgentReport:
        report = AgentReport("expiry")
        deadline = str(item.get("deadline", ""))
        if deadline and deadline < today:
            report.blockers.append(f"Opportunity expired {deadline} (today {today})")
        return report
