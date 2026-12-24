"""Deterministic code syntax and structure checks."""

from __future__ import annotations

import ast
import re
from typing import Any


def validate_python_code(code: str) -> list[str]:
    """Parse Python code with ast.parse; return list of error strings."""
    if not code.strip():
        return ["Empty Python code block."]
    try:
        ast.parse(code)
        return []
    except SyntaxError as exc:
        return [f"Python syntax error at line {exc.lineno}: {exc.msg}"]


def validate_sql_code(code: str) -> list[str]:
    """Perform lightweight deterministic SQL sanity checks."""
    stripped = code.strip()
    if not stripped:
        return ["Empty SQL code block."]
    if stripped.count("(") != stripped.count(")"):
        return ["Unbalanced parentheses in SQL query."]
    if not re.search(r"\b(SELECT|WITH|INSERT|UPDATE|DELETE|MERGE|CREATE|ALTER)\b", stripped, re.IGNORECASE):
        return ["SQL block does not contain a recognized SQL statement keyword."]
    return []


# Fallback/mock briefs used to attach these Python references to every topic, so a SQL
# COUNT(*) Reel shipped citing the Python generators glossary (Dec 2026 captions).
# They are only relevant when the content is actually about Python generators.
_FALLBACK_REFERENCE_MARKERS = (
    "docs.python.org/3/glossary.html#term-generator",
    "docs.python.org/3/",
    "example.com/official-documentation-placeholder",
)


def validate_reference_relevance(spec: dict[str, Any]) -> list[str]:
    """Block known generic fallback references on unrelated topics."""
    topic_text = " ".join(
        str(spec.get(key, "")) for key in ("topic", "title", "category", "learning_objective")
    ).casefold()
    if "python" in topic_text or "generator" in topic_text:
        return []
    blockers: list[str] = []
    for ref in spec.get("references", []) or []:
        url = ref.get("url", "") if isinstance(ref, dict) else str(ref)
        if any(marker in url for marker in _FALLBACK_REFERENCE_MARKERS):
            blockers.append(
                f"Reference does not match the topic: {url}. "
                "Replace the generic fallback reference with an official source for this topic."
            )
    return blockers


def run_deterministic_checks(content_format: str, spec: dict[str, Any]) -> list[str]:
    """Run deterministic structural and code checks on a content spec."""
    blockers: list[str] = []

    if not spec.get("learning_objective"):
        blockers.append("Missing learning_objective.")
    if not spec.get("references"):
        blockers.append("Missing official references.")
    blockers.extend(validate_reference_relevance(spec))
    blockers.extend(validate_motion_consistency(spec))

    code_items: list[tuple[str, str]] = []
    if content_format == "reel":
        scenes = spec.get("scenes", [])
        if len(scenes) < 3:
            blockers.append("Reel must have at least 3 scenes.")
        from content_platform.quality.topic_specific import is_placeholder_text

        for idx, sc in enumerate(scenes, start=1):
            if not sc.get("narration", "").strip():
                blockers.append(f"Reel scene {idx} has empty narration.")
            for field in ("body", "narration", "headline"):
                text = str(sc.get(field, ""))
                if "…" in text or text.rstrip().endswith("..."):
                    blockers.append(
                        f"Reel scene {idx} {field} is ellipsis-truncated: {text!r}")
                if is_placeholder_text(text, str(spec.get("topic", ""))):
                    blockers.append(
                        f"Reel scene {idx} {field} is stock/filler text: {text!r}")
            if sc.get("code"):
                code_items.append((sc.get("language", "python"), sc["code"]))
    elif content_format == "carousel":
        slides = spec.get("slides", [])
        if len(slides) < 4:
            blockers.append("Carousel must have at least 4 slides.")
        for idx, sl in enumerate(slides, start=1):
            if not sl.get("title", "").strip():
                blockers.append(f"Carousel slide {idx} has empty title.")
            if sl.get("code"):
                code_items.append((sl.get("language", "python"), sl["code"]))
    elif content_format == "guide":
        sections = spec.get("sections", [])
        if len(sections) < 3:
            blockers.append("Guide must have at least 3 sections.")
        for sec in sections:
            if sec.get("code"):
                code_items.append((sec.get("language", "python"), sec["code"]))

    # 25 Dec 2026: lesson-style reels (guides_lesson, Data Trap, simple
    # explainer) show code as a list of short on-screen lines, often a
    # fragment like "WHERE ts >= ..." or ">>> round(2.5)". Those are not
    # programs: the trap proofs run the real code separately. Parsing them
    # crashed generation ('list' object has no attribute 'strip') and would
    # flag fragments as syntax errors, so they are only checked for content.
    display_only = spec.get("format") in ("guides_lesson", "simple_explainer")
    for lang, code in code_items:
        if isinstance(code, (list, tuple)):
            lines = [str(c) for c in code]
            if not any(ln.strip() for ln in lines):
                blockers.append("Empty code block.")
                continue
            code = "\n".join(lines)
        if display_only:
            continue
        norm = str(lang or "python").strip().lower()
        if norm == "python":
            blockers.extend(validate_python_code(code))
        elif norm == "sql":
            blockers.extend(validate_sql_code(code))

    return blockers


def validate_motion_consistency(spec: dict[str, Any]) -> list[str]:
    """Run #86 guards: promise count == delivered cards, unique numbering,
    no ellipsis-truncated terminal code, CTA keyword present."""
    blockers: list[str] = []
    scenes = spec.get("scenes", []) or []
    if spec.get("archetype") != "motion_tutorial":
        return blockers
    cards = [s for s in scenes if s.get("scene_type") in ("tool_card", "mechanism")]
    indices = [s.get("card_index") for s in cards]
    if len(indices) != len(set(indices)):
        blockers.append(f"Motion card numbering not unique: {indices}")
    promised = None
    for s in scenes:
        m = re.search(r"\b(\d+)\s+(?:fixes|tools|sites|ways)\b",
                      f"{s.get('headline','')} {s.get('body','')}", re.I)
        if m:
            promised = int(m.group(1)); break
    if promised is not None and promised != len(cards):
        blockers.append(
            f"Motion promises {promised} fixes but delivers {len(cards)} cards.")
    for s in scenes:
        for ln in s.get("terminal_lines", []) or []:
            if "…" in str(ln) or str(ln).rstrip().endswith("..."):
                blockers.append(f"Truncated terminal line: {ln}")
    cta = [s for s in scenes if s.get("scene_type") == "cta"]
    if not cta or not cta[-1].get("keyword"):
        blockers.append("Motion CTA scene missing comment keyword.")
    return blockers
