"""Catalog of the 20-page PDF guides that commenters receive, and the rules that tie a post to one.

A post offers a guide when its caption says "Comment KEYWORD". The guide is found, in order, by:
1. the guide's title written in the caption ("the complete 20-page SQL for Data Engineers PDF"),
2. the keyword itself when it belongs to one guide (SQL, SPARK, RAG ...),
3. the post's topic words and category.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CATALOG_PATH = Path(__file__).resolve().parents[3] / "config" / "lead_magnets.json"

# "Comment 'SQL'", "comment SQL", "Comment “RAG”" -> keyword. Keywords are written in capitals in
# captions, so only an all-caps word counts; this keeps "comment which topic you want" from matching.
_KEYWORD_RE = re.compile(r"\bcomment\s+['\"‘’“”]?([A-Z][A-Z0-9]{1,14})\b['\"‘’“”]?", re.IGNORECASE)


@dataclass(frozen=True)
class Guide:
    id: str
    file: str
    title: str
    keyword: str
    categories: tuple[str, ...] = field(default_factory=tuple)
    terms: tuple[str, ...] = field(default_factory=tuple)


class LeadMagnetCatalog:
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self.guides = [
            Guide(g["id"], g["file"], g["title"], g["keyword"].upper(), tuple(g.get("categories", [])), tuple(g.get("terms", [])))
            for g in data.get("guides", [])
        ]
        self.pages_base_url = str(data.get("pages_base_url", "")).rstrip("/")
        self.raw_base_url = str(data.get("raw_base_url", "")).rstrip("/")
        self.generic_keywords = {k.upper() for k in data.get("generic_keywords", [])}
        self.dm_template = data.get("dm_template") or "Here's the free 20-page {title} PDF you asked for: {url}"

    @classmethod
    def load(cls, path: Path | None = None) -> "LeadMagnetCatalog":
        return cls(json.loads(Path(path or CATALOG_PATH).read_text(encoding="utf-8")))

    def by_id(self, guide_id: str) -> Guide | None:
        return next((g for g in self.guides if g.id == guide_id), None)

    def pdf_urls(self, guide: Guide) -> list[str]:
        """Preferred link first (GitHub Pages), then the raw file as a fallback."""
        return [u for u in (f"{self.pages_base_url}/{guide.file}" if self.pages_base_url else "",
                            f"{self.raw_base_url}/{guide.file}" if self.raw_base_url else "") if u]

    # --- choosing a guide -------------------------------------------------------

    def for_topic(self, topic: str, category: str = "") -> Guide:
        """Best guide for a post about `topic`; every post gets one (Data Engineering Roadmap by default)."""
        text = f" {topic.lower()} "
        best, best_score = None, 0.0
        for g in self.guides:
            score = 0.0
            for term in g.terms:
                if re.search(rf"(?<![a-z0-9]){re.escape(term.lower())}(?![a-z0-9])", text):
                    score += 2 + len(term.split())  # longer phrases are more specific
            if category and category in g.categories:
                score += 1.5
            if score > best_score:
                best, best_score = g, score
        return best or self.by_id("data-engineering") or self.guides[0]

    @staticmethod
    def keyword_from_caption(caption: str) -> str | None:
        """The all-caps keyword a caption offers ("Comment RANK ..."), or None."""
        for m in _KEYWORD_RE.finditer(caption or ""):
            if m.group(1).isupper():
                return m.group(1).upper()
        return None

    def for_caption(self, caption: str) -> tuple[str | None, Guide | None]:
        """(keyword, guide) offered by a caption, or (None, None) when it offers no PDF."""
        caption = caption or ""
        keyword = self.keyword_from_caption(caption)
        if not keyword:
            return None, None
        low = caption.lower()
        titled = [g for g in self.guides if g.title.lower() in low]
        if titled:
            return keyword, max(titled, key=lambda g: len(g.title))
        keyed = [g for g in self.guides if g.keyword == keyword]
        if len(keyed) == 1:
            return keyword, keyed[0]
        first_line = next((ln for ln in caption.splitlines() if ln.strip()), "")
        topic_line = next((ln for ln in caption.splitlines() if ln.strip().startswith("📌")), first_line)
        return keyword, self.for_topic(topic_line.strip("📌 ").strip())

    def keywords_for(self, keyword: str) -> set[str]:
        """Words that count as asking for the PDF: the post's keyword, plus GUIDE/PDF."""
        return {keyword.upper(), *self.generic_keywords}

    @staticmethod
    def comment_asks(text: str, keywords: set[str]) -> bool:
        """True when the comment contains one of the keywords as a whole word (any case)."""
        words = set(re.findall(r"[a-z0-9]+", (text or "").lower()))
        return any(k.lower() in words for k in keywords)

    def dm_text(self, guide: Guide, url: str) -> str:
        return self.dm_template.format(title=guide.title, url=url)

    @staticmethod
    def caption_cta_for(guide: Guide) -> str:
        return f"📘 Comment {guide.keyword} (any word works) and I'll DM you the free 20-page {guide.title} PDF."

    def caption_cta(self, guide: Guide) -> str:
        return self.caption_cta_for(guide)
