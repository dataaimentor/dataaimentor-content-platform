"""Topic-specific deterministic content + sentence-boundary trimming.

Root cause this guards (18 Dec 2026): when the real model failed, the gateway
silently fell back to the mock model, whose brief carried the same stock
sentences and Python-generator example for *every* topic. Those sentences
reached published scripts/PDFs. The builders here replace known stock/filler
with deterministic content derived from the actual topic and its concepts.
They deliberately frame fallback content as checks/questions to verify
against the topic's own docs instead of inventing facts, benchmarks or URLs.
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

# Stock text written by the old mock/deterministic fallbacks for every topic.
_PLACEHOLDER_PATTERNS = [
    r"is the requested technical subject",
    r"should be understood from the official references",
    r"illustrative example for",
    r"core concepts and architecture of",
    r"how .{3,80} works in production systems",
    r"operational trade-offs and common pitfalls of",
    r"understand how .{3,80} works in production pipelines and when to apply it",
    r"understand the core mechanics and practical trade-offs of",
    r"core architecture of .{3,80}$",
    r"memory and reliability trade-offs in production",
    r"foundational pattern in .{2,60} that improves maintainability",
    r"deterministic (fallback|record validation|strategy)",
    r"stop loading million-row etl files into python lists",
    r"use python generators to stream records without materializing",
    r"trying to iterate over the same generator object twice",
    r"calling len\(\) directly on a generator",
    r"skipping schema validation at pipeline boundaries",
    r"verify (against|behavior against) official (docs|documentation|release notes)",
    r"focuses on etl memory safety and single-pass pitfalls",
    r"^concrete (implementation example|production pattern)\.?$",
    r"^# example$",
    r"^master these fundamentals before deploying to production:?$",
    r"stream_rows|validate_records",
]
_PLACEHOLDER_RE = [re.compile(p, re.IGNORECASE) for p in _PLACEHOLDER_PATTERNS]

_STOP = {
    "what", "is", "are", "a", "an", "the", "of", "for", "to", "in", "on",
    "with", "and", "vs", "versus", "explained", "explain", "how", "why",
    "your", "you", "using", "use", "guide", "introduction", "intro",
}


def is_placeholder_text(text: Any, topic: str = "") -> bool:
    """True for known stock filler. Python-generator text is only filler when
    the topic is not actually about Python generators."""
    value = str(text or "").strip()
    if not value:
        return False
    topic_l = topic.casefold()
    generator_topic = "generator" in topic_l or ("python" in topic_l and "stream" in topic_l)
    for pattern in _PLACEHOLDER_RE:
        if not pattern.search(value):
            continue
        if generator_topic and re.search(
            r"generator|stream_rows|million-row|python lists", value, re.IGNORECASE
        ):
            continue
        return True
    return False


def sentence_trim(text: Any, limit: int) -> str:
    """Trim to ``limit`` chars at a sentence boundary; never an ellipsis.

    Keeps whole sentences that fit. If even the first sentence is too long,
    cuts at a word boundary and ends the fragment as a complete sentence, so
    narration/body text never trails off with ``…``/``...`` mid-thought.
    """
    value = " ".join(str(text or "").split()).replace("…", "").strip()
    value = re.sub(r"\.\.\.+$", ".", value)
    if len(value) <= limit:
        return value
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", value) if s.strip()]
    kept: list[str] = []
    for sentence in sentences:
        candidate = " ".join([*kept, sentence])
        if len(candidate) <= limit:
            kept.append(sentence)
        else:
            break
    if kept:
        return " ".join(kept)
    cut = value[:limit].rsplit(" ", 1)[0].rstrip(" ,;:—-")
    if cut and cut[-1] not in ".!?":
        cut += "."
    return cut


def word_trim(text: Any, limit: int) -> str:
    """Trim a headline/label to ``limit`` chars at a word boundary, no ellipsis."""
    value = " ".join(str(text or "").split()).replace("…", "").strip()
    value = re.sub(r"\.\.\.+$", "", value).strip()
    if len(value) <= limit:
        return value
    cut = value[:limit].rsplit(" ", 1)[0].rstrip(" ,;:—-")
    return cut or value[:limit].rstrip()


def _topic_parts(topic: str) -> list[str]:
    """Named parts of a topic: 'ROW_NUMBER vs RANK' -> [ROW_NUMBER, RANK]."""
    cleaned = re.sub(r"\([^)]*\)", " ", topic or "").strip(" ?.")
    parts = re.split(r"\s+(?:vs\.?|versus|and)\s+|[:/]", cleaned, flags=re.IGNORECASE)
    out: list[str] = []
    for part in parts:
        part = " ".join(part.split()).strip(" ?.,")
        # Drop leading question framing: "What is a Vector Database" -> "Vector Database"
        part = re.sub(
            r"^(what is|what are|how does|how do|why|explained:?)\s+(a\s+|an\s+|the\s+)?",
            "", part, flags=re.IGNORECASE,
        ).strip()
        if part and part.casefold() not in {p.casefold() for p in out}:
            out.append(part)
    return out or [cleaned or "this topic"]


def _short_name(topic: str) -> str:
    """Topic name short enough to repeat in narration without bloating it."""
    name = _topic_parts(topic)[0]
    name = re.sub(r"\s+explained$", "", name, flags=re.IGNORECASE)
    words = name.split()
    return " ".join(words[:4]) if len(words) > 4 else name


def topic_concepts(topic: str, existing: Any = None, category: str = "") -> list[str]:
    """Real concepts if present, else concepts derived from the topic itself."""
    concepts = [
        str(c).strip() for c in (existing or [])
        if str(c).strip() and not is_placeholder_text(c, topic)
    ]
    if len(concepts) >= 2:
        return concepts
    parts = _topic_parts(topic)
    derived: list[str] = []
    if len(parts) >= 2:
        derived += [f"{part}: what it returns" for part in parts[:3]]
        derived.append(f"{' vs '.join(parts[:3])} on the same input")
    else:
        name = _short_name(topic)
        derived = [
            f"{name}: inputs, state and outputs",
            f"{name}: the edge case that breaks first",
            f"Proving {name} before you ship it",
        ]
    for concept in derived:
        if concept.casefold() not in {c.casefold() for c in concepts}:
            concepts.append(concept)
    return concepts[:6]


def _example(topic: str, concepts: list[str]) -> dict[str, str]:
    topic_l = topic.casefold()
    if "generator" in topic_l or ("python" in topic_l and "stream" in topic_l):
        return {
            "language": "python",
            "code": (
                "def stream_rows(rows):\n"
                "    for row in rows:\n"
                "        if row.get('active'):\n"
                "            yield row['id']\n\n"
                "print(list(stream_rows([{'id': 1, 'active': True},"
                " {'id': 2, 'active': False}])))"
            ),
            "explanation": f"Streams active rows one at a time for {topic}, "
                           "without building the full list first.",
            "expected_output": "[1]",
        }
    checks = "\n".join(f"check: {c}" for c in concepts[:3])
    return {
        "language": "checklist",
        "code": f"# {topic}: run these checks on one real input\n{checks}",
        "explanation": f"Run each {_short_name(topic)} check on one real "
                       "input and compare the result before shipping.",
        "expected_output": f"Each {_short_name(topic)} check passes.",
    }


def _mistakes(topic: str, concepts: list[str]) -> list[str]:
    parts = _topic_parts(topic)
    if len(parts) >= 2:
        return [
            f"Assuming {' and '.join(parts[:2])} behave the same on the same input.",
            f"Testing {topic} only on clean input and never on duplicates, nulls or edge cases.",
        ]
    return [
        f"Shipping {_short_name(topic)} without testing its edge case on real input.",
        f"Copying a {_short_name(topic)} snippet without checking its version and defaults.",
    ]


def build_topic_specific_brief(
    topic: str,
    category: str = "",
    *,
    brief_id: str = "",
    checked_at: str = "",
    difficulty: str = "intermediate",
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A complete brief built only from the topic/category/concepts at hand."""
    existing = existing or {}
    concepts = topic_concepts(topic, existing.get("key_concepts"), category)
    parts = _topic_parts(topic)
    if len(parts) >= 2:
        explanation = (
            f"{topic} is a comparison, so the only honest test is the same input "
            f"through each side: {', '.join(parts[:3])}. "
            f"Where their outputs differ on that input is the whole lesson, "
            f"especially on duplicates, nulls and edge cases."
        )
        objective = (
            f"Predict what {' and '.join(parts[:2])} each do on the same "
            "input, including edge cases, before you run it."
        )
    else:
        explanation = (
            f"{_short_name(topic)} comes down to inputs, state and outputs. "
            "Test each check on one real input before trusting it in production."
        )
        objective = (
            f"Explain {_short_name(topic)} through its inputs, state and "
            "outputs, and name the edge case to test first."
        )
    refs = [
        r for r in (existing.get("official_references") or [])
        if isinstance(r, dict) and r.get("url")
        and not _unrelated_reference(str(r["url"]), topic)
    ]
    return {
        "brief_id": brief_id or str(existing.get("brief_id") or "brief-topic-specific"),
        "topic": topic,
        "category": category or str(existing.get("category") or "Data Engineering"),
        "target_audience": str(existing.get("target_audience")
                               or "Data and AI engineers preparing for interviews and production work"),
        "learning_objective": objective,
        "difficulty": difficulty if difficulty in ("beginner", "intermediate", "advanced") else "intermediate",
        "key_concepts": concepts,
        "technical_explanation": explanation,
        "practical_example": _example(topic, concepts),
        "common_mistakes": _mistakes(topic, concepts),
        # No invented URLs: unrelated stock references are dropped, not
        # replaced with a guessed official link.
        "official_references": refs,
        "recommended_formats": ["reel", "carousel", "guide"],
        "differentiation": f"Built around the exact checks that decide {_short_name(topic)} on real input.",
        "confidence_level": "low",
        "version_caveats": [f"Check the {_short_name(topic)} version and defaults your system actually runs."],
        "checked_at": checked_at or str(existing.get("checked_at") or ""),
    }


def _unrelated_reference(url: str, topic: str) -> bool:
    topic_l = topic.casefold()
    if "example.com" in url:
        return True
    if "docs.python.org" in url and "python" not in topic_l and "generator" not in topic_l:
        return True
    return False


def sanitize_brief(brief: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Replace stock/filler fields with topic-specific content.

    Returns (clean_brief, changed_field_names). Real model fields that are
    not known filler are kept untouched.
    """
    if not isinstance(brief, dict) or not brief.get("topic"):
        return brief, []
    topic = str(brief["topic"])
    clean = deepcopy(brief)
    changed: list[str] = []
    replacement = build_topic_specific_brief(
        topic, str(brief.get("category") or ""), existing=brief,
        brief_id=str(brief.get("brief_id") or ""),
        checked_at=str(brief.get("checked_at") or ""),
        difficulty=str(brief.get("difficulty") or "intermediate"),
    )

    def swap(field: str) -> None:
        if clean.get(field) != replacement[field]:
            clean[field] = replacement[field]
            changed.append(field)

    if is_placeholder_text(clean.get("learning_objective"), topic):
        swap("learning_objective")
    concepts = clean.get("key_concepts") or []
    if len([c for c in concepts if not is_placeholder_text(c, topic)]) < 2:
        swap("key_concepts")
    if is_placeholder_text(clean.get("technical_explanation"), topic):
        swap("technical_explanation")
    example = clean.get("practical_example") or {}
    if (is_placeholder_text(example.get("code"), topic)
            or is_placeholder_text(example.get("explanation"), topic)):
        swap("practical_example")
    mistakes = clean.get("common_mistakes") or []
    if not mistakes or all(is_placeholder_text(m, topic) for m in mistakes):
        swap("common_mistakes")
    elif any(is_placeholder_text(m, topic) for m in mistakes):
        clean["common_mistakes"] = [m for m in mistakes if not is_placeholder_text(m, topic)]
        changed.append("common_mistakes")
    refs = clean.get("official_references") or []
    kept_refs = [r for r in refs
                 if not (isinstance(r, dict) and _unrelated_reference(str(r.get("url", "")), topic))]
    if len(kept_refs) != len(refs):
        clean["official_references"] = kept_refs
        changed.append("official_references")
    if is_placeholder_text(clean.get("differentiation"), topic):
        swap("differentiation")
    caveats = clean.get("version_caveats") or []
    if any(is_placeholder_text(c, topic) for c in caveats):
        clean["version_caveats"] = replacement["version_caveats"]
        changed.append("version_caveats")
    return clean, changed


def sanitize_strategy(
    strategy: dict[str, Any], brief: dict[str, Any], *, force_cards: bool = False
) -> tuple[dict[str, Any], list[str]]:
    """Replace stock strategy hook/objective/cards with topic-specific ones."""
    if not isinstance(strategy, dict):
        return strategy, []
    topic = str(brief.get("topic") or "this topic")
    clean = deepcopy(strategy)
    changed: list[str] = []
    concepts = topic_concepts(topic, brief.get("key_concepts"))
    if is_placeholder_text(clean.get("hook"), topic) or not str(clean.get("hook") or "").strip():
        parts = _topic_parts(topic)
        clean["hook"] = (
            f"{parts[0]} vs {parts[1]}: same input, different result."
            if len(parts) >= 2 else f"Most engineers get {parts[0]} wrong. Here is the check."
        )
        changed.append("hook")
    if is_placeholder_text(clean.get("learning_objective"), topic) or not str(clean.get("learning_objective") or "").strip():
        clean["learning_objective"] = (
            brief.get("learning_objective")
            if not is_placeholder_text(brief.get("learning_objective"), topic)
            else None) or (
            f"Explain {topic} through its inputs, state and outputs.")
        changed.append("learning_objective")
    if is_placeholder_text(clean.get("rationale"), topic):
        clean["rationale"] = f"Topic-specific checks for {topic}, derived from the brief concepts."
        changed.append("rationale")
    cards = clean.get("motion_cards")
    if isinstance(cards, list) and cards and any(
        is_placeholder_text(c.get("title"), topic) or is_placeholder_text(c.get("body"), topic)
        for c in cards if isinstance(c, dict)
    ):
        clean.pop("motion_cards", None)
        changed.append("motion_cards")
    if force_cards and not clean.get("motion_cards"):
        # Cards from the brief's own concepts so the script is never the
        # generic trap/code filler when the strategy model was mock/fallback.
        def _card(concept: str) -> dict[str, str]:
            before, _, after = concept.partition(":")
            # "ROW_NUMBER: what it returns" -> ROW_NUMBER;
            # "Apache Spark OOM Errors: inputs, state and outputs" -> the
            # distinguishing half, so the three card titles differ.
            title = before if after and " " not in before.strip() else (after or before)
            return {
                "title": word_trim(title.strip()[:1].upper() + title.strip()[1:], 44),
                "body": sentence_trim(
                    f"{concept}. Test it on one real input and compare the output.",
                    160),
                "kind": "concept",
            }

        clean["motion_cards"] = [_card(concept) for concept in concepts[:3]]
        changed.append("motion_cards")
    return clean, changed
