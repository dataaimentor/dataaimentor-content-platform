"""Canonical registry of the exactly-20 named pipeline agents.

One source of truth for who runs, in what order, with which skill, what
they consume/produce, and how they degrade. Policy (18 Dec 2026): every
agent is warn-not-block — a failure records a warning in the spec audit
trail and the reel still publishes. Only catastrophic issues (false or
unverified claims, exact duplicate, missing/silent media, unfixable
keyword/PDF mismatch — enforced in quality/quality_gate.py) may block.

``implementation`` is honest about depth:
  real     — substantive logic runs in this repo on every reel
  wrapper  — thin agent over existing subsystem logic (renderer, poller,
             publisher, archive, analytics snapshots)
  scaffold — plan/manifest only; the side effect lives elsewhere and is
             named in ``role`` (never claimed as done here)
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from content_platform.agents.departments import seat_of, skills_for
from content_platform.models.model_router import (
    DEFAULT_AGENT_FALLBACK_POOL, rotated_keys)


@dataclass(frozen=True)
class AgentSpec:
    id: str
    name: str
    stage: str
    role: str
    skill: str            # id in skills/registry.json
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    fallback: str         # warn-not-block behaviour on failure
    implementation: str   # real | wrapper | scaffold

    @property
    def department(self) -> str:
        return seat_of(self.id)["department"]

    @property
    def pair_role(self) -> str:
        return seat_of(self.id)["pair_role"]

    @property
    def partner(self) -> str:
        return seat_of(self.id)["partner"]

    @property
    def monitor(self) -> str:
        return seat_of(self.id)["monitor"]

    @property
    def skills(self) -> tuple[str, ...]:
        """All skills this agent carries (primary + department + common)."""
        return skills_for(self.id, self.skill)

    @property
    def model_fallback_chain(self) -> tuple[str, ...]:
        """This agent's rotated real-model chain, mock last (see model_router)."""
        return tuple(rotated_keys(
            self.id, list(DEFAULT_AGENT_FALLBACK_POOL)) + ["mock-reasoning"])

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self),
                "model_fallback_chain": list(self.model_fallback_chain),
                "department": self.department,
                "pair_role": self.pair_role, "partner": self.partner,
                "monitor": self.monitor, "skills": list(self.skills)}


AGENTS: tuple[AgentSpec, ...] = (
    AgentSpec("topic_scout", "TopicScout", "discover",
              "Rank archetypes/hook formulas from competitor patterns + analytics feedback",
              "topic-scout", ("topic", "analytics_scores"),
              ("recommended_reel_archetype", "hook_formulas"),
              "warn; default motion_tutorial archetype", "real"),
    AgentSpec("opportunity_scout", "OpportunityScout", "discover",
              "Filter opportunity candidates to verified official listings with deadlines; never invent openings",
              "opportunity-verification", ("candidates",),
              ("verified_candidates",),
              "warn; drop unverified candidates, reel proceeds as tutorial", "real"),
    AgentSpec("hook_agent", "HookAgent", "write",
              "Generate and score candidate hooks, pick the strongest",
              "hook-writing", ("topic", "brief", "strategy_hook"),
              ("hook", "hook_candidates"),
              "warn; keep strategy hook", "real"),
    AgentSpec("scriptwriter", "Scriptwriter", "write",
              "Enforce 10-micro-scene structure, 28-45s, promise==delivered cards",
              "script-structure", ("spec.scenes", "brief"),
              ("structure_report", "cards"),
              "warn only; structure issues never empty a slot", "real"),
    AgentSpec("fact_check", "FactCheckAgent", "verify",
              "Forbidden phrases, unsupported %/x claims, missing references (factual_checks)",
              "fact-check", ("spec", "references"),
              ("factual_warnings", "catastrophic_blockers"),
              "warn; only false/unverified claims are catastrophic (QualityGate blocks)", "wrapper"),
    AgentSpec("visual_director", "VisualDirector", "direct",
              "Assign a living visual + motion plan to every scene; one focal element",
              "visual-direction", ("spec.scenes", "archetype"),
              ("scene.motion_plan", "format"),
              "warn; default MOTION_PLAN per scene type", "real"),
    AgentSpec("storyboard_agent", "StoryboardAgent", "direct",
              "ShotCraft: map every beat to a shot recipe before render",
              "shotcraft", ("spec.scenes", "uniqueness.anim"),
              ("spec.storyboard",),
              "warn; renderer uses scene_type defaults", "real"),
    AgentSpec("uniqueness_agent", "UniquenessAgent", "direct",
              "Combinatorial combination (palette/theme/format/font/layout/mascot/CTA/pace/anim/sticker pack), anti-repeat re-roll",
              "uniqueness", ("topic", "archetype", "history"),
              ("spec.uniqueness", "spec.format", "spec.voice_pace"),
              "warn; similarity re-rolls, exact duplicate is catastrophic in QualityGate", "real"),
    AgentSpec("typography_agent", "TypographyAgent", "direct",
              "Validate font pair from uniqueness combo, headline length/word budget for muted reading",
              "typography", ("uniqueness.font_pair", "scene.headline"),
              ("typography_report",),
              "warn; fallback Poppins/JetBrains pair at render (ensure_fonts)", "real"),
    AgentSpec("palette_agent", "PaletteAgent", "direct",
              "WCAG contrast of ink/primary on palette base; generated-palette sanity",
              "palette", ("uniqueness.palette",),
              ("contrast_ratios",),
              "warn; palette still ships (dark jewel base by construction)", "real"),
    AgentSpec("motion_agent", "MotionAgent", "direct",
              "Motion density: >=3 simultaneous motions/scene, no hold >6s, nothing static",
              "motion-animation", ("scene.motion_plan", "scene.duration_sec"),
              ("motion_report",),
              "warn only; Remotion renderer animates regardless", "real"),
    AgentSpec("voice_agent", "VoiceAgent", "produce",
              "English voice-only narration plan (Piper preferred, edge-tts fallback), translation-safe",
              "script-structure", ("voiceover_script", "voice_pace"),
              ("voice_plan",),
              "warn; renderer TTS retry ladder then fallback WAV (media QA catches silence)", "wrapper"),
    AgentSpec("caption_cta", "CaptionCtaAgent", "produce",
              "Keyword CTA first caption line, hook second, <=5 hashtags; auto-fix upstream in pipeline",
              "caption-cta", ("caption", "keyword"),
              ("caption_report",),
              "warn; pipeline prepends keyword line if missing", "real"),
    AgentSpec("pdf_agent", "PdfAgent", "produce",
              "Per-Reel keyword PDF plan; generation in lead_magnet.per_reel post-QA",
              "pdf-generation", ("keyword", "topic"),
              ("pdf_plan",),
              "warn; fallback PDF then catalog guide (pipeline)", "wrapper"),
    AgentSpec("qa_critic", "QaCritic", "verify",
              "Aggregate promise/muted-readability/clutter critics as warnings, publish-by-default",
              "qa-critique", ("spec",),
              ("qa_warnings",),
              "warn-not-block by design; catastrophic only via QualityGate", "real"),
    AgentSpec("frame_qa_critic", "FrameQaCritic", "verify",
              "ShotCraft frame QA: recipe per beat, opening/outro, clutter, holds",
              "shotcraft", ("spec.storyboard", "spec.scenes"),
              ("frame_qa_warnings",),
              "warn only", "real"),
    AgentSpec("analytics_feedback", "AnalyticsFeedbackAgent", "learn",
              "Score archetypes (comments/1k views) from saved metric snapshots, bias TopicScout",
              "analytics-feedback", ("data_dir snapshots",),
              ("archetype_scores",),
              "warn; empty scores = competitor-pattern ranking", "real"),
    AgentSpec("community_agent", "CommunityAgent", "engage",
              "Pinned-comment + keyword-reply plan, save/share/follow ask check; DM delivery is comment poller",
              "community", ("keyword", "caption", "topic"),
              ("community_plan",),
              "warn; poller still delivers PDF on keyword comment", "real"),
    AgentSpec("publisher_agent", "PublisherAgent", "publish",
              "Pre-publish readiness manifest (keyword/caption/media plan); actual publish = publishing executor + publish_scheduled.py",
              "publishing", ("spec", "keyword", "caption"),
              ("publish_manifest",),
              "warn; queue/executor remain authoritative, never blocks queueing", "scaffold"),
    AgentSpec("archivist_agent", "ArchivistAgent", "archive",
              "Audit-completeness check + archive manifest; writing = ArchiveManager in pipeline",
              "archiving", ("spec.motion_studio audit", "uniqueness"),
              ("archive_manifest",),
              "warn; archive write attempted regardless", "real"),
)

assert len(AGENTS) == 20, "roster must stay exactly 20 agents"
# Department seats: 8 departments x (maker+critic) + 4 monitors = 20.
assert sum(1 for a in AGENTS if a.pair_role == "maker") == 8
assert sum(1 for a in AGENTS if a.pair_role == "critic") == 8
assert sum(1 for a in AGENTS if a.pair_role == "monitor") == 4
assert len({a.id for a in AGENTS}) == 20
assert len({a.name for a in AGENTS}) == 20

AGENTS_BY_ID: dict[str, AgentSpec] = {a.id: a for a in AGENTS}


def registry_as_dicts() -> list[dict[str, Any]]:
    return [a.as_dict() for a in AGENTS]
