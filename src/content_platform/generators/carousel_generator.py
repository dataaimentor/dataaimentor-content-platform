"""Carousel specification generator producing carousel.schema.json-validated specs.

Two archetypes share this generator:

``standard`` (legacy)
    5-7 slide educational carousel, validated against ``carousel.schema.json``.

``handbook_carousel``
    The comment-engine archetype from the competitor deep-dive (18 Dec 2026):
    8-20 slides that preview the *actual* per-Reel keyword PDF — cover hook,
    contents with PDF page numbers, one preview slide per PDF section
    (splitting/merging sections to hit the slide budget), the production
    checklist, and a final keyword CTA slide. The caption (keyword CTA on
    line 1, hook second, <=5 hashtags) is built into the spec so the
    coordinator can publish it verbatim.

    NOTE: ``carousel.schema.json`` still caps slides at 10 and enumerates the
    legacy slide types, so handbook specs (new types: ``contents``,
    ``preview``, ``checklist``) are intentionally NOT validated against it;
    they are self-validated in :meth:`CarouselGenerator.generate_handbook`.
    The schema/config bump is the coordinator's integration step.
"""

from __future__ import annotations

import math
import re
from typing import Any, Iterable, Sequence

from content_platform.core.state_manager import StateManager
from content_platform.intelligence.growth_playbook import hashtags_for, playbook_entry
from content_platform.quality.topic_specific import sanitize_brief, sentence_trim
from content_platform.lead_magnet.per_reel import (
    caption_cta as per_reel_caption_cta,
    derive_keyword,
    pdf_sections,
    sanitise_keyword,
    suggested_keyword_from,
)

HANDBOOK_ARCHETYPE = "handbook_carousel"
HANDBOOK_MIN_SLIDES = 8
HANDBOOK_MAX_SLIDES = 20  # Instagram carousel hard cap
_MAX_BULLET_CHARS = 170
_MAX_BULLETS_PER_SLIDE = 6
_CONTENTS_PER_SLIDE = 11
# Mirrors lead_magnet.per_reel.build_pdf pagination (cover + contents pages,
# then 38 wrapped lines per section page) so contents page numbers and the
# caption page count describe the PDF that will actually be DM'd.
_PDF_LINES_PER_PAGE = 38
_PDF_WRAP_WIDTH = 92


def _clean_line(raw: Any) -> str:
    text = re.sub(r"\s+", " ", str(raw)).strip()
    text = re.sub(r"^-\s*\[\s*\]\s*", "", text)  # "- [ ] ..." checklist items
    text = re.sub(r"^[-•]\s*", "", text)
    return text.strip()


def _shorten(text: str, limit: int = _MAX_BULLET_CHARS) -> str:
    # Sentence-boundary trim; never an ellipsis trailing off mid-thought.
    return sentence_trim(text, limit)


def _reference_bullet(text: str) -> str:
    """'Title: https://…' -> 'Title (domain)' — URLs are unreadable on a slide."""
    match = re.match(r"^(.*?):\s*https?://([^/\s]+)", text)
    if match and match.group(1).strip():
        return f"{match.group(1).strip()} ({match.group(2)})"
    return text


def _normalise_sections(
    sections: Iterable[Any] | None,
) -> list[dict[str, Any]]:
    """Accept pdf_sections() tuples or {title/heading, lines/bullets} dicts."""
    normalised: list[dict[str, Any]] = []
    for entry in sections or []:
        if isinstance(entry, dict):
            title = str(entry.get("title") or entry.get("heading") or "").strip()
            raw_lines = entry.get("lines") or entry.get("bullets") or []
            code = str(entry.get("code") or "")
            language = str(entry.get("language") or "python")
        elif isinstance(entry, (tuple, list)) and len(entry) == 2:
            title, raw_lines = str(entry[0]).strip(), entry[1]
            code, language = "", "python"
        else:
            continue
        bullets: list[str] = []
        code_lines: list[str] = []
        for raw in raw_lines or []:
            line = str(raw)
            if line.startswith("    ") and line.strip():  # indented = worked-example code
                code_lines.append(line.strip())
                continue
            cleaned = _clean_line(line)
            if cleaned.startswith("Worked example ("):
                language = cleaned[len("Worked example ("):].rstrip("):") or language
                continue
            if cleaned:
                bullets.append(_shorten(_reference_bullet(cleaned)))
        if code_lines and not code:
            code = "\n".join(code_lines[:10])
        bullets = list(dict.fromkeys(bullets))  # dedupe, keep order
        if title and (bullets or code):
            normalised.append(
                {"title": title, "bullets": bullets, "code": code, "language": language}
            )
    return normalised


def _pdf_page_starts(sections: Sequence[dict[str, Any]]) -> tuple[list[int], int]:
    """(start page per section, total pages) mirroring build_pdf pagination."""
    starts: list[int] = []
    page = 3  # p.1 cover, p.2 contents
    for section in sections:
        starts.append(page)
        wrapped = 0
        lines = list(section["bullets"])
        if section.get("code"):
            lines += section["code"].splitlines()
        for line in lines:
            wrapped += max(1, math.ceil(len(line) / _PDF_WRAP_WIDTH)) + 1  # + blank line
        page += max(1, math.ceil(wrapped / _PDF_LINES_PER_PAGE))
    return starts, page - 1


def _split_chunk(chunk: dict[str, Any]) -> list[dict[str, Any]] | None:
    bullets = chunk["bullets"]
    if len(bullets) < 2:
        return None
    mid = math.ceil(len(bullets) / 2)
    halves = []
    for part in (bullets[:mid], bullets[mid:]):
        halves.append({**chunk, "bullets": part, "code": "" if halves else chunk.get("code", "")})
    return halves


def _plan_preview_chunks(
    sections: list[dict[str, Any]], slots: int
) -> list[dict[str, Any]]:
    """One chunk per PDF section, split/merged to exactly fill ``slots``."""
    chunks: list[dict[str, Any]] = [
        {**s, "bullets": s["bullets"][:_MAX_BULLETS_PER_SLIDE], "section_titles": [s["title"]]}
        for s in sections
    ]
    # Too many sections: merge adjacent pairs (smallest first) — contents
    # still lists every section, previews just share a slide.
    while len(chunks) > slots and len(chunks) > 1:
        idx = min(
            range(len(chunks) - 1),
            key=lambda i: len(chunks[i]["bullets"]) + len(chunks[i + 1]["bullets"]),
        )
        a, b = chunks[idx], chunks[idx + 1]
        merged = {
            "title": f"{a['title']} + {b['title']}",
            "bullets": (a["bullets"] + b["bullets"])[:_MAX_BULLETS_PER_SLIDE],
            "code": a.get("code") or b.get("code") or "",
            "language": a.get("language", "python"),
            "pdf_page": a.get("pdf_page"),
            "section_titles": a["section_titles"] + b["section_titles"],
        }
        chunks[idx:idx + 2] = [merged]
    # Too few: split the densest chunk until the budget is filled. Sentence
    # splitting long bullets is the last resort before navigation filler.
    while len(chunks) < slots:
        splittable = [c for c in chunks if len(c["bullets"]) >= 2]
        if not splittable:
            break
        target = max(splittable, key=lambda c: len(c["bullets"]))
        halves = _split_chunk(target)
        if not halves:
            break
        idx = chunks.index(target)
        chunks[idx:idx + 1] = halves
    return chunks


class CarouselGenerator:
    """Generates multi-slide educational Carousel specs from a ResearchBrief."""

    SCHEMA_FILE = "carousel.schema.json"
    ARCHETYPE = HANDBOOK_ARCHETYPE
    MIN_SLIDES = HANDBOOK_MIN_SLIDES
    MAX_SLIDES = HANDBOOK_MAX_SLIDES

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    # -- legacy standard carousel -------------------------------------------

    def generate(
        self,
        content_id: str,
        brief: dict[str, Any],
        archetype: str | None = None,
        **handbook_kwargs: Any,
    ) -> dict[str, Any]:
        """Build a CarouselSpec; ``archetype='handbook_carousel'`` dispatches
        to :meth:`generate_handbook` (extra kwargs are forwarded)."""
        if archetype == HANDBOOK_ARCHETYPE:
            return self.generate_handbook(content_id, brief, **handbook_kwargs)
        if archetype not in (None, "carousel", "standard"):
            raise ValueError(f"Unknown carousel archetype: {archetype!r}")
        if set(handbook_kwargs) - {"keyword"}:
            raise TypeError(f"Unexpected kwargs for standard carousel: {sorted(handbook_kwargs)}")
        brief, _changed = sanitize_brief(brief)
        topic = brief["topic"]
        # Dynamic per-post keyword: slide CTA, caption and DM'd PDF must agree.
        kw = sanitise_keyword(handbook_kwargs.pop("keyword", None)) or derive_keyword(
            topic, str(brief.get("hook") or ""), suggested_keyword_from(brief))
        concepts = brief.get("key_concepts", [])
        example = brief.get("practical_example", {})
        mistakes = brief.get("common_mistakes", [])
        refs = [r["url"] for r in brief.get("official_references", []) if r.get("url")]

        slides: list[dict[str, Any]] = [
            {
                "slide_type": "cover",
                "title": topic,
                "subtitle": f"{brief.get('category', 'Engineering')} • {brief.get('difficulty', 'intermediate').title()}",
                "bullets": [brief["learning_objective"]],
            },
            {
                "slide_type": "concept",
                "title": "Core Mechanics",
                "bullets": [
                    sentence_trim(brief["technical_explanation"], 180),
                    *[c for c in concepts[:3]],
                ],
            },
            {
                "slide_type": "code",
                "title": "Production Pattern",
                "bullets": [example.get("explanation", "Practical implementation.")],
                "code": example.get("code", ""),
                "language": example.get("language", "python"),
            },
        ]

        if mistakes:
            slides.append(
                {
                    "slide_type": "comparison",
                    "title": "Common Pitfalls to Avoid",
                    "bullets": mistakes[:3],
                }
            )

        slides.append(
            {
                "slide_type": "takeaway",
                "title": "Key Takeaways",
                "bullets": [
                    brief["learning_objective"],
                    *concepts[:2],
                ],
            }
        )

        slides.append(
            {
                "slide_type": "cta",
                "title": f"Comment {kw}",
                "subtitle": "@dataaimentor",
                "keyword": kw,
                "bullets": [
                    f"Comment {kw} below and I'll DM you the free {topic} PDF.",
                    "Save & share with your team for architecture & interview prep.",
                ],
            }
        )

        spec: dict[str, Any] = {
            "content_id": content_id,
            "topic": topic,
            "difficulty": brief.get("difficulty", "intermediate"),
            "learning_objective": brief["learning_objective"],
            "slides": slides,
            "keyword": kw,
            "cta": f"Comment {kw} for the free PDF. Save this carousel and follow @dataaimentor for daily Data & AI guides.",
            "references": refs,
        }
        self.state.validate(spec, self.SCHEMA_FILE)
        return spec

    # -- handbook carousel ----------------------------------------------------

    def generate_handbook(
        self,
        content_id: str,
        brief: dict[str, Any],
        *,
        spec: dict[str, Any] | None = None,
        keyword: str | None = None,
        pdf_offer: dict[str, Any] | None = None,
        sections: Iterable[Any] | None = None,
        hook: str | None = None,
        target_slides: int | None = None,
    ) -> dict[str, Any]:
        """Build an 8-20 slide handbook spec previewing the per-Reel PDF.

        ``spec`` is the Reel spec (hook/scenes/references) and ``pdf_offer``
        the dict from ``create_per_reel_lead_magnet`` (keyword/title/pages/url);
        both optional — sections default to ``per_reel.pdf_sections(spec,
        brief)``, i.e. exactly what the DM'd PDF contains, and the keyword is
        derived with the same collision rules as the Reel's. Pass ``sections``
        explicitly when the PDF was built from custom sections.
        """
        spec = spec or {}
        offer = dict(pdf_offer or {})
        topic = str(spec.get("topic") or brief.get("topic") or "").strip()
        if not topic:
            raise ValueError("handbook carousel needs a topic (brief or spec)")
        objective = str(
            spec.get("learning_objective") or brief.get("learning_objective") or ""
        ).strip()
        category = str(brief.get("category") or spec.get("category") or "Data Engineering")
        difficulty = str(brief.get("difficulty") or spec.get("difficulty") or "intermediate")
        if difficulty not in ("beginner", "intermediate", "advanced"):
            difficulty = "intermediate"
        refs = [
            r["url"] for r in brief.get("official_references", []) if isinstance(r, dict) and r.get("url")
        ] or [str(r) for r in spec.get("references", []) if r]

        hook_text = (
            hook
            or spec.get("hook")
            or brief.get("hook")
            or (playbook_entry(topic) or {}).get("hook")
            or f"Most engineers get {topic} wrong."
        ).strip()

        # One keyword everywhere: explicit, offer and derived must agree.
        offer_kw = sanitise_keyword(offer.get("keyword")) if offer.get("keyword") else None
        explicit_kw = sanitise_keyword(keyword) if keyword else None
        if keyword and not explicit_kw:
            raise ValueError(f"Invalid handbook keyword: {keyword!r}")
        if offer_kw and explicit_kw and offer_kw != explicit_kw:
            raise ValueError(f"Keyword mismatch: offer {offer_kw} vs explicit {explicit_kw}")
        kw = explicit_kw or offer_kw or derive_keyword(
            topic, hook_text, suggested_keyword_from(spec, brief)
        )

        raw_sections = sections if sections is not None else pdf_sections(spec, brief)
        pdf_secs = _normalise_sections(raw_sections)
        if not pdf_secs:
            raise ValueError("handbook carousel needs at least one PDF section to preview")
        starts, estimated_pages = _pdf_page_starts(pdf_secs)
        for section, start in zip(pdf_secs, starts):
            section["pdf_page"] = start
        pages = int(offer.get("pages") or 0) or estimated_pages
        title = str(offer.get("title") or "").strip() or (
            topic if "guide" in topic.lower() else f"{topic} Guide"
        )

        checklist_secs = [s for s in pdf_secs if "checklist" in s["title"].lower()]
        preview_secs = [s for s in pdf_secs if s not in checklist_secs] or pdf_secs
        checklist_bullets = (
            checklist_secs[0]["bullets"][:7]
            if checklist_secs
            else self._synthetic_checklist(brief, objective)
        )

        contents_slides = max(1, math.ceil(len(pdf_secs) / _CONTENTS_PER_SLIDE))
        overhead = 1 + contents_slides + 2  # cover + contents + checklist + CTA
        if target_slides is None:
            total = min(HANDBOOK_MAX_SLIDES, max(HANDBOOK_MIN_SLIDES, overhead + len(preview_secs)))
        else:
            total = min(HANDBOOK_MAX_SLIDES, max(HANDBOOK_MIN_SLIDES, int(target_slides)))
        preview_slots = max(1, total - overhead)
        chunks = _plan_preview_chunks(preview_secs, preview_slots)
        # Sparse briefs may not split far enough; functional navigation slides
        # (never invented technical claims) keep the 8-slide floor honest.
        filler = self._navigation_slides(topic, objective, kw, pages)
        while overhead + len(chunks) < HANDBOOK_MIN_SLIDES and filler:
            chunks.append(filler.pop(0))

        slides: list[dict[str, Any]] = [self._cover_slide(
            hook_text, topic, objective, category, difficulty, kw, pages, pdf_secs)]
        slides.extend(self._contents_slides(pdf_secs, pages, title))
        slides.extend(self._preview_slides(chunks))
        slides.append({
            "slide_type": "checklist",
            "title": "Production checklist",
            "subtitle": "Tick these off before you ship",
            "bullets": checklist_bullets,
            "pdf_page": checklist_secs[0]["pdf_page"] if checklist_secs else None,
        })
        slides.append(self._cta_slide(kw, title, pages))

        hashtags = hashtags_for(category, str(brief.get("pillar") or spec.get("pillar") or ""))[:5]
        caption = self._caption(kw, title, pages, hook_text, pdf_secs, hashtags)
        handbook_spec: dict[str, Any] = {
            "content_id": content_id,
            "topic": topic,
            "archetype": HANDBOOK_ARCHETYPE,
            "format": "carousel",
            "difficulty": difficulty,
            "learning_objective": objective,
            "hook": hook_text,
            "keyword": kw,
            "slides": slides,
            "cta": caption.splitlines()[0],
            "caption": caption,
            "hashtags": hashtags,
            "references": refs,
            "lead_magnet": {
                "keyword": kw,
                "title": title,
                "pages": pages,
                "url": offer.get("url"),
            },
            "pdf": {
                "title": title,
                "pages": pages,
                "sections": [
                    {"title": s["title"], "page": s["pdf_page"]} for s in pdf_secs
                ],
            },
        }
        self._validate_handbook(handbook_spec)
        return handbook_spec

    # -- handbook pieces ------------------------------------------------------

    @staticmethod
    def _synthetic_checklist(brief: dict[str, Any], objective: str) -> list[str]:
        items = [
            f"I can explain {c} without looking it up."
            for c in brief.get("key_concepts", [])[:5] if str(c).strip()
        ]
        if objective:
            items.append(objective)
        items += [f"I have checked: {c}" for c in brief.get("version_caveats", [])[:2]]
        items.append("I ran the worked example and changed one input to see what breaks.")
        return items[:7]

    @staticmethod
    def _navigation_slides(
        topic: str, objective: str, keyword: str, pages: int
    ) -> list[dict[str, Any]]:
        return [
            {
                "title": "How to use this handbook",
                "bullets": [
                    "Swipe the preview, then comment the keyword for the full PDF.",
                    "Run the worked example before reading the checklist.",
                    "Tick the production checklist on your next real pipeline.",
                    f"The PDF is {pages} pages — save it next to your runbook.",
                ],
                "code": "", "language": "python", "pdf_page": None,
                "section_titles": ["How to use this handbook"],
            },
            {
                "title": "What you will be able to do",
                "bullets": [b for b in (
                    objective,
                    f"Explain {topic} to a teammate in two minutes.",
                    "Spot the common mistakes in code review, before production does.",
                ) if b],
                "code": "", "language": "python", "pdf_page": None,
                "section_titles": ["What you will be able to do"],
            },
        ]

    @staticmethod
    def _cover_slide(
        hook: str, topic: str, objective: str, category: str, difficulty: str,
        keyword: str, pages: int, sections: list[dict[str, Any]],
    ) -> dict[str, Any]:
        inside = " • ".join(s["title"] for s in sections[:3])
        bullets = [b for b in (
            objective,
            f"Inside the free {pages}-page PDF: {inside}" + (
                f" + {len(sections) - 3} more sections" if len(sections) > 3 else ""),
            "Swipe to preview every section >",
        ) if b]
        return {
            "slide_type": "cover",
            "title": hook,
            "subtitle": f"{topic} • {category} • {difficulty.title()}",
            "bullets": bullets,
            "keyword": keyword,
            "badge": f"FREE {pages}-PAGE HANDBOOK",
        }

    @staticmethod
    def _contents_slides(
        sections: list[dict[str, Any]], pages: int, title: str
    ) -> list[dict[str, Any]]:
        entries = [
            f"{i}. {s['title']} — p. {s['pdf_page']}"
            for i, s in enumerate(sections, start=1)
        ]
        slides = []
        for start in range(0, len(entries), _CONTENTS_PER_SLIDE):
            part = start // _CONTENTS_PER_SLIDE + 1
            slides.append({
                "slide_type": "contents",
                "title": "What's inside" if part == 1 else f"What's inside ({part})",
                "subtitle": f"{title} • {pages} pages",
                "bullets": entries[start:start + _CONTENTS_PER_SLIDE],
            })
        return slides

    @staticmethod
    def _preview_slides(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        totals: dict[str, int] = {}
        for chunk in chunks:
            totals[chunk["title"]] = totals.get(chunk["title"], 0) + 1
        seen: dict[str, int] = {}
        slides = []
        for chunk in chunks:
            seen[chunk["title"]] = seen.get(chunk["title"], 0) + 1
            title = chunk["title"]
            if totals[title] > 1:
                title = f"{title} · {seen[title]}/{totals[title]}"
            slide: dict[str, Any] = {
                "slide_type": "preview",
                "title": title,
                "subtitle": "Preview from the PDF",
                "bullets": chunk["bullets"],
                "section_titles": chunk.get("section_titles", [chunk["title"]]),
                "pdf_page": chunk.get("pdf_page"),
            }
            if chunk.get("code"):
                slide["code"] = chunk["code"]
                slide["language"] = chunk.get("language", "python")
            slides.append(slide)
        return slides

    @staticmethod
    def _cta_slide(keyword: str, title: str, pages: int) -> dict[str, Any]:
        return {
            "slide_type": "cta",
            "title": f"Comment {keyword}",
            "subtitle": f"Free {pages}-page {title} PDF",
            "bullets": [
                f"Comment {keyword} below and I'll DM you the PDF.",
                "Save this carousel for your next interview or code review.",
                "Share it with one engineer who needs it.",
                "Follow @dataaimentor for one Data & AI lesson a day.",
            ],
            "keyword": keyword,
        }

    @staticmethod
    def _caption(
        keyword: str, title: str, pages: int, hook: str,
        sections: list[dict[str, Any]], hashtags: list[str],
    ) -> str:
        # Line 1 is the only line visible before "more": keyword CTA first,
        # hook second, <=5 hashtags last (CaptionCtaAgent contract).
        cta_line = per_reel_caption_cta(
            {"keyword": keyword, "title": title, "pages": pages})
        inside = " • ".join(s["title"] for s in sections[:4])
        if len(sections) > 4:
            inside += f" + {len(sections) - 4} more"
        lines = [
            cta_line, "", hook, "",
            f"📖 Inside: {inside}",
            "🔖 Save this carousel for your next interview or code review, "
            "and share it with one engineer who needs it.",
            "➕ Follow @dataaimentor for one Data & AI lesson a day.",
            "", " ".join(hashtags),
        ]
        return "\n".join(lines)

    @staticmethod
    def _validate_handbook(spec: dict[str, Any]) -> None:
        slides = spec["slides"]
        keyword = spec["keyword"]
        problems: list[str] = []
        if not HANDBOOK_MIN_SLIDES <= len(slides) <= HANDBOOK_MAX_SLIDES:
            problems.append(f"{len(slides)} slides outside 8-20")
        types = [s["slide_type"] for s in slides]
        if types[0] != "cover" or "contents" not in types[1:3]:
            problems.append(f"must open cover -> contents, got {types[:3]}")
        if types[-1] != "cta" or keyword not in slides[-1]["title"]:
            problems.append("final slide must be the keyword CTA")
        if "checklist" not in types or types.index("checklist") > len(types) - 2:
            problems.append("checklist slide must precede the CTA")
        if "preview" not in types:
            problems.append("no PDF preview slides")
        first_line = spec["caption"].splitlines()[0]
        if keyword not in first_line or not first_line.startswith("📘 Comment "):
            problems.append("caption line 1 must be the keyword CTA")
        if len(spec["hashtags"]) > 5:
            problems.append(f"{len(spec['hashtags'])} hashtags > 5")
        for slide in slides:
            if not slide.get("title") or not slide.get("bullets"):
                problems.append(f"slide missing title/bullets: {slide.get('slide_type')}")
        if problems:
            raise ValueError("Invalid handbook carousel: " + "; ".join(problems))
