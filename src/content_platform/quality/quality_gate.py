"""Unified Quality Gate combining deterministic, factual, media, and AI QA checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from content_platform.agents.technical_qa_agent import TechnicalQAAgent
from content_platform.quality.deterministic_checks import run_deterministic_checks
from content_platform.quality.factual_checks import run_factual_checks
from content_platform.quality.media_checks import (
    check_carousel_media,
    check_pdf_media,
    check_reel_media,
)


@dataclass
class QualityGateResult:
    """Final quality gate verdict for a content item."""

    approved: bool
    overall_score: float
    blockers: list[str] = field(default_factory=list)
    qa_report: dict[str, Any] = field(default_factory=dict)


class QualityGate:
    """Enforces deterministic, factual, media, and AI QA thresholds."""

    def __init__(self, qa_agent: TechnicalQAAgent, quality_rules: dict[str, Any]) -> None:
        self.qa_agent = qa_agent
        self.rules = quality_rules

    def evaluate(
        self,
        content_format: str,
        spec: dict[str, Any],
        media_assets: dict[str, Any] | None = None,
    ) -> QualityGateResult:
        """Run all quality gates; any blocker rejects approval."""
        blockers: list[str] = []
        blockers.extend(run_deterministic_checks(content_format, spec))
        blockers.extend(run_factual_checks(spec, self.rules))

        if media_assets:
            if content_format == "reel" and media_assets.get("audio_fallback"):
                blockers.append("Voiceover synthesis fell back to synthetic tone; human-sounding narration is required.")
            if content_format == "reel" and "video" in media_assets:
                blockers.extend(check_reel_media(Path(media_assets["video"]), self.rules))
            elif content_format == "carousel" and "slides" in media_assets:
                blockers.extend(
                    check_carousel_media([Path(p) for p in media_assets["slides"]], self.rules)
                )
            elif content_format == "guide" and "pdf" in media_assets:
                blockers.extend(check_pdf_media(Path(media_assets["pdf"]), self.rules))

        qa_res = self.qa_agent.run({
            "format": content_format,
            "content_spec": spec,
            "quality_rules": self.rules,
        })
        qa_data = qa_res.data
        blockers.extend(qa_data.get("critical_blockers", []))

        if not qa_res.success or qa_res.status != "COMPLETED" or qa_res.used_fallback:
            blockers.append(
                f"Technical QA did not complete an independent model review "
                f"(status={qa_res.status}, fallback={qa_res.used_fallback})."
            )
        try:
            qa_provider = self.qa_agent.gateway.router.resolve(self.qa_agent.model_alias).provider
        except Exception:
            qa_provider = "unavailable"
        if qa_provider == "mock":
            blockers.append("Mock QA provider cannot authorize content for publishing.")

        thresholds = self.rules.get("qa_thresholds", {})
        score_fields = {
            "overall_score": ("min_overall_score", 7.5),
            "technical_correctness_score": ("min_technical_score", 8.0),
            "educational_clarity_score": ("min_clarity_score", 7.0),
            "evidence_quality_score": ("min_evidence_score", 7.0),
        }
        try:
            overall = float(qa_data.get("overall_score", 0.0))
        except (TypeError, ValueError):
            overall = 0.0
            blockers.append("Technical QA returned a non-numeric overall score.")

        for field_name, (threshold_name, default_minimum) in score_fields.items():
            try:
                score = float(qa_data.get(field_name, 0.0))
            except (TypeError, ValueError):
                score = 0.0
                blockers.append(f"Technical QA returned a non-numeric {field_name}.")
            minimum = float(thresholds.get(threshold_name, default_minimum))
            if not 0.0 <= score <= 10.0:
                blockers.append(f"{field_name}={score} is outside the valid 0-10 range.")
            elif field_name == "overall_score" and score <= minimum:
                blockers.append(
                    f"overall_score {score} must be strictly greater than {minimum} "
                    "(75/100) to approve."
                )
            elif score < minimum:
                blockers.append(f"{field_name} {score} below threshold {minimum}.")

        if qa_data.get("approval_recommendation") != "approve":
            blockers.append("Technical QA agent did not explicitly recommend approval.")

        approved = len(blockers) == 0
        return QualityGateResult(
            approved=approved,
            overall_score=overall,
            blockers=blockers,
            qa_report=qa_data,
        )
