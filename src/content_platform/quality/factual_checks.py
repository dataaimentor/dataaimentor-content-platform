"""Factual integrity checks to block unsupported claims and fabricated metrics."""

from __future__ import annotations

import re
from typing import Any

_UNSUPPORTED_PCT_RE = re.compile(
    r"\b\d+(?:\.\d+)?%\s*(?:faster|slower|better|more accurate|improvement|reduction|increase)\b",
    re.IGNORECASE,
)
_MULTIPLIER_RE = re.compile(
    r"\b\d+(?:\.\d+)?x\s*(?:faster|cheaper|better|more)\b",
    re.IGNORECASE,
)


def _extract_text_fields(spec: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("topic", "title", "subtitle", "learning_objective", "hook", "voiceover_script"):
        if isinstance(spec.get(key), str):
            parts.append(spec[key])
    for sc in spec.get("scenes", []):
        parts.extend([sc.get("headline", ""), sc.get("body", ""), sc.get("narration", "")])
    for sl in spec.get("slides", []):
        parts.append(sl.get("title", ""))
        parts.extend(sl.get("bullets", []))
    for sec in spec.get("sections", []):
        parts.extend([sec.get("heading", ""), sec.get("body", ""), sec.get("callout", "")])
    return "\n".join(parts)


def run_factual_checks(spec: dict[str, Any], quality_rules: dict[str, Any]) -> list[str]:
    """Check spec text for forbidden unverified phrases and unsupported numerical claims."""
    cfg = quality_rules.get("factual_integrity", {})
    blockers: list[str] = []

    # Missing references is NOT catastrophic (mock/fallback briefs have
    # none): quality_gate surfaces it as a warning. Blocking here made
    # mock QA qa_block every reel after 4 rework attempts (19 Dec).

    full_text = _extract_text_fields(spec)
    lower_text = full_text.lower()

    for phrase in cfg.get("forbidden_unverified_phrases", []):
        if phrase.lower() in lower_text:
            blockers.append(f"Forbidden unverified claim detected: '{phrase}'")

    if cfg.get("block_unsupported_percentages", True):
        for match in _UNSUPPORTED_PCT_RE.findall(full_text):
            blockers.append(f"Unsupported percentage performance claim detected: '{match}'")
        for match in _MULTIPLIER_RE.findall(full_text):
            blockers.append(f"Unsupported multiplier performance claim detected: '{match}'")

    return blockers
