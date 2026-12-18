"""Quality gate: publish by default, block only the catastrophic.

User policy (18 Dec 2026): "QA should not block unless its very very
worst" — promise/clutter/uniqueness/score issues are warnings (auto-fixed
upstream where possible), never an empty slot. Blockers are only:
  * broken render / missing or silent audio (media checks),
  * false/unverified claims (factual checks),
  * exact duplicate reel (same uniqueness combination + topic in history),
  * unfixable keyword/PDF mismatch (fallback generation handles it first).
"""
from __future__ import annotations

import logging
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

logger = logging.getLogger(__name__)


@dataclass
class QualityGateResult:
    approved: bool
    overall_score: float
    blockers: list[str] = field(default_factory=list)   # catastrophic only
    warnings: list[str] = field(default_factory=list)   # publish anyway
    qa_report: dict[str, Any] = field(default_factory=dict)


def _is_catastrophic_media(message: str) -> bool:
    markers = ("missing reel video", "no audio", "audio stream", "mean volume",
               "missing carousel slide", "missing pdf", "valid %pdf",
               "could not probe")
    return any(m in message.lower() for m in markers)


class QualityGate:
    """Warn/fix/regenerate by default; block only catastrophic failures."""

    def __init__(self, qa_agent: TechnicalQAAgent, quality_rules: dict[str, Any]) -> None:
        self.qa_agent = qa_agent
        self.rules = quality_rules

    def evaluate(self, content_format: str, spec: dict[str, Any],
                 media_assets: dict[str, Any] | None = None) -> QualityGateResult:
        blockers: list[str] = []
        warnings: list[str] = []
        warnings.extend(run_deterministic_checks(content_format, spec))
        if content_format == "reel":
            # Scrambled-layout class (owner-rejected SAMPLING reel):
            # estimated zone overlaps are catastrophic, not taste.
            from content_platform.agents.shotcraft import layout_overlap_blockers
            blockers.extend(layout_overlap_blockers(spec))
        blockers.extend(run_factual_checks(spec, self.rules))
        if not spec.get("references"):
            warnings.append("Missing official references (warning only, publishing)")
        if media_assets:
            media: list[str] = []
            if content_format == "reel" and "video" in media_assets:
                media = check_reel_media(Path(media_assets["video"]), self.rules)
            elif content_format == "carousel" and "slides" in media_assets:
                media = check_carousel_media([Path(p) for p in media_assets["slides"]], self.rules)
            elif content_format == "guide" and "pdf" in media_assets:
                media = check_pdf_media(Path(media_assets["pdf"]), self.rules)
            for message in media:
                (blockers if _is_catastrophic_media(message) else warnings).append(message)
        uniqueness = spec.get("uniqueness") or {}
        if uniqueness.get("combo_id"):
            try:
                from content_platform.agents.uniqueness import load_history
                for entry in load_history():
                    if entry.get("combo_id") == uniqueness["combo_id"] and \
                            entry.get("topic") == spec.get("topic"):
                        blockers.append(
                            f"Exact duplicate reel: combination {uniqueness['combo_id']} "
                            "already published for this topic")
            except Exception:  # noqa: BLE001
                pass
        qa_res = self.qa_agent.run({"format": content_format, "content_spec": spec})
        qa_data = dict(qa_res.data)
        # Record which model actually did QA; mock QA approving everything
        # must be visible, not indistinguishable from a real review.
        qa_data["model_provider"] = getattr(qa_res, 'model_provider', None)
        qa_data["model_name"] = getattr(qa_res, 'model_name', None)
        qa_data["used_mock"] = getattr(qa_res, 'used_mock', None)
        qa_data["used_model_fallback"] = getattr(qa_res, 'used_model_fallback', None)
        qa_data["used_deterministic_fallback"] = getattr(qa_res, 'used_fallback', False)
        qa_data["fallback_reason"] = getattr(qa_res, 'fallback_reason', None)
        if (getattr(qa_res, 'used_mock', False) or getattr(qa_res, 'used_fallback', False)
                or getattr(qa_res, 'used_model_fallback', False)):
            from content_platform.utils.logging import loud_model_warning
            warning = (
                f"QA review by {getattr(qa_res, 'model_provider', None)}/{getattr(qa_res, 'model_name', None)} "
                f"(requested {getattr(qa_res, 'requested_provider', None)}/"
                f"{getattr(qa_res, 'requested_model_name', None)}); deterministic checks still ran")
            loud_model_warning(warning)
            warnings.append(warning)
        warnings.extend(qa_data.get("critical_blockers", []))
        overall = float(qa_data.get("overall_score", 0.0))
        min_overall = float(self.rules.get("qa_thresholds", {}).get("min_overall_score", 7.5))
        if overall <= min_overall:
            warnings.append(f"QA score {overall} <= {min_overall} (warning only, publishing)")
        if qa_data.get("approval_recommendation") == "reject":
            warnings.append("Technical QA recommended rejection (warning only)")
        if warnings:
            logger.warning("QA warnings (publishing anyway): %s", "; ".join(warnings))
        return QualityGateResult(
            approved=len(blockers) == 0, overall_score=overall,
            blockers=blockers, warnings=warnings,
            qa_report={**qa_data, "warnings": warnings})
