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
from content_platform.agents.shotcraft import frame_qa, storyboard
from content_platform.agents.skills import load_skills
from content_platform.agents.uniqueness import apply_uniqueness, load_history, uniqueness_blockers
from content_platform.quality.deterministic_checks import validate_motion_consistency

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
]

HOOK_FORMULAS = [
    "outcome + constraint",
    "N free X",
    "curiosity question",
    "complete notes, N pages",
    "contrarian experiment / benchmark",
    "mistake / interview trap",
]

# Every scene type must animate at least these layers simultaneously.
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
            motions = MOTION_PLAN.get(str(scene.get("scene_type")), [])
            scene["motion_plan"] = motions
            if len(motions) < 3:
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
    """Keyword first line, hook second, <=5 hashtags (competitor pattern)."""

    MAX_HASHTAGS = 5

    def review(self, caption: str, keyword: str) -> AgentReport:
        report = AgentReport("caption_cta")
        lines = [ln for ln in caption.splitlines() if ln.strip()]
        if not lines or keyword.upper() not in lines[0].upper():
            report.blockers.append("Caption line 1 must carry the comment keyword")
        tags = re.findall(r"#\w+", caption)
        if len(tags) > self.MAX_HASHTAGS:
            report.blockers.append(f"{len(tags)} hashtags > {self.MAX_HASHTAGS}")
        report.notes.append(f"{len(tags)} hashtags, keyword on line 1")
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
            motions = scene.get("motion_plan") or MOTION_PLAN.get(str(scene.get("scene_type")), [])
            if len(motions) < 3:
                report.blockers.append(
                    f"{scene.get('scene_type')} scene would read as a slideshow")
            if float(scene.get("duration_sec", 0)) > 6:
                report.blockers.append(
                    f"{scene.get('scene_type')} scene holds {scene['duration_sec']}s (>6s)")
        report.notes.append("Acceptance: any 2s window has >=3 moving elements")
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
        report.notes.append("One focal element/scene, <=24 on-screen words")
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
    """Scores archetypes from saved snapshots; feeds the TopicScout."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir

    def archetype_scores(self) -> dict[str, float]:
        scores: dict[str, float] = {}
        if not self.data_dir:
            return scores
        for path in sorted(Path(self.data_dir).rglob("*.json"))[-40:]:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            rows = data if isinstance(data, list) else data.get("posts", [])
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict):
                    continue
                archetype = str(row.get("archetype") or "")
                views = float(row.get("views") or 0)
                comments = float(row.get("comments") or 0)
                if archetype and views > 0:
                    scores[archetype] = scores.get(archetype, 0.0) + comments / views * 1000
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
            f"{u['cta']} CTA, pace {u['pace']}, anim seed {u['anim']}")
        for warning in uniqueness_blockers(u, history):
            report.notes.append(f"uniqueness warning: {warning}")
        return report


class MotionStudio:
    """Runs the agent chain over a motion spec; attaches an audit report."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.topic_scout = TopicScoutAgent()
        self.hook_agent = HookAgent()
        self.scriptwriter = ScriptwriterAgent()
        self.visual_director = VisualDirectorAgent()
        self.voice_agent = VoiceAgent()
        self.caption_agent = CaptionCtaAgent()
        self.pdf_agent = PdfAgent()
        self.storyboard_agent = StoryboardAgent()
        self.uniqueness_agent = UniquenessAgent()
        self.critics = [PromiseConsistencyCritic(), MotionDensityCritic(),
                        MutedReadabilityCritic(), ClutterCritic(), FrameQaCritic()]
        self.analytics = AnalyticsFeedbackAgent(data_dir)

    def run(self, spec: dict[str, Any], brief: dict[str, Any] | None = None) -> dict[str, Any]:
        brief = brief or {}
        keyword = ""
        for scene in spec.get("scenes", []):
            if scene.get("keyword"):
                keyword = str(scene["keyword"])
        reports: list[AgentReport] = [
            self.uniqueness_agent.direct(spec),
            self.scriptwriter.review(spec),
            self.visual_director.direct(spec),
            self.storyboard_agent.direct(spec),
        ]
        reports.extend(critic.review(spec) for critic in self.critics)
        blockers = [b for r in reports for b in r.blockers]
        # Skills layer: reusable SKILL.md instructions per archetype,
        # applied by every agent in the chain (audit-attached).
        skills = load_skills(str(spec.get("archetype", "")))
        # Format comes from the uniqueness combination (rotation with
        # anti-repeat), not a fixed archetype mapping.
        spec["format"] = (spec.get("uniqueness") or {}).get(
            "format", format_for_archetype(str(spec.get("archetype", ""))))
        spec["motion_studio"] = {
            "storyboard": spec.get("storyboard", []),
            "format": spec["format"],
            "uniqueness": spec.get("uniqueness", {}),
            "skills_applied": [sk["id"] for sk in skills],
            "agents": [r.agent for r in reports] + [
                "topic_scout", "hook_agent", "voice_agent", "caption_cta", "storyboard_agent", "frame_qa_critic",
                "pdf_agent", "analytics_feedback", "render_agent(remotion)"],
            "topic_scout": self.topic_scout.scout(
                str(spec.get("topic", "")), self.analytics.archetype_scores()),
            "voice": self.voice_agent.plan(spec),
            "pdf": self.pdf_agent.plan(keyword, str(spec.get("topic", ""))),
            "notes": [n for r in reports for n in r.notes],
            "blockers": blockers,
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
