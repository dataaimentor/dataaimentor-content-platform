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
            if content_format == "reel" and "video" in media_assets:
                blockers.extend(check_reel_media(Path(media_assets["video"]), self.rules))
            elif content_format == "carousel" and "slides" in media_assets:
                blockers.extend(
                    check_carousel_media([Path(p) for p in media_assets["slides"]], self.rules)
                )
            elif content_format == "guide" and "pdf" in media_assets:
                blockers.extend(check_pdf_media(Path(media_assets["pdf"]), self.rules))

        qa_res = self.qa_agent.run({"format": content_format, "content_spec": spec})
        qa_data = qa_res.data
        blockers.extend(qa_data.get("critical_blockers", []))

        thresholds = self.rules.get("qa_thresholds", {})
        overall = float(qa_data.get("overall_score", 0.0))
        min_overall = float(thresholds.get("min_overall_score", 7.5))
        if overall <= min_overall:
            blockers.append(f"Overall QA score {overall} must be strictly greater than {min_overall}.")

        if qa_data.get("approval_recommendation") == "reject":
            blockers.append("Technical QA agent recommended rejection.")

        approved = len(blockers) == 0
        return QualityGateResult(
            approved=approved,
            overall_score=overall,
            blockers=blockers,
            qa_report=qa_data,
        )
