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

    code_items: list[tuple[str, str]] = []
    if content_format == "reel":
        scenes = spec.get("scenes", [])
        if len(scenes) < 3:
            blockers.append("Reel must have at least 3 scenes.")
        for idx, sc in enumerate(scenes, start=1):
            if not sc.get("narration", "").strip():
                blockers.append(f"Reel scene {idx} has empty narration.")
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

    for lang, code in code_items:
        norm = lang.strip().lower()
        if norm == "python":
            blockers.extend(validate_python_code(code))
        elif norm == "sql":
            blockers.extend(validate_sql_code(code))

    return blockers
