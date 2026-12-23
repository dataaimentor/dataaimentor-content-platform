"""Text/metadata extraction from fetched pages (stdlib; pypdf optional)."""
from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any


class _TextParser(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.title = ""
        self.meta: dict[str, str] = {}
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.SKIP:
            self._skip += 1
        if tag == "title":
            self._in_title = True
        if tag == "meta":
            key = a.get("property") or a.get("name") or ""
            if key and a.get("content"):
                self.meta[key.lower()] = a["content"]

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False
        if tag in {"p", "div", "li", "h1", "h2", "h3", "br"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip and data.strip():
            self.parts.append(data.strip())


def extract_html(body: bytes, url: str = "") -> dict[str, Any]:
    parser = _TextParser()
    parser.feed(body.decode("utf-8", "replace"))
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(parser.parts)).strip()
    return {"url": url, "title": parser.title.strip(),
            "description": parser.meta.get("description", "")
            or parser.meta.get("og:description", ""),
            "author": parser.meta.get("author", ""),
            "published": parser.meta.get("article:published_time", ""),
            "licence": parser.meta.get("license", ""),
            "text": text, "words": len(text.split())}


def extract_pdf(body: bytes, url: str = "") -> dict[str, Any]:
    try:
        import io
        from pypdf import PdfReader  # optional open-source dependency
        reader = PdfReader(io.BytesIO(body))
        text = "\n".join((p.extract_text() or "") for p in reader.pages[:30])
        return {"url": url, "title": "", "text": text.strip(),
                "words": len(text.split()), "pages": len(reader.pages)}
    except Exception as exc:
        return {"url": url, "title": "", "text": "", "words": 0,
                "error": f"pdf extract unavailable: {exc}"}


def extract(body: bytes, content_type: str, url: str = "") -> dict[str, Any]:
    if "pdf" in content_type:
        return extract_pdf(body, url)
    if "html" in content_type or body[:200].lstrip().lower().startswith(b"<!doctype"):
        return extract_html(body, url)
    text = body.decode("utf-8", "replace")
    return {"url": url, "title": "", "text": text.strip(),
            "words": len(text.split())}
