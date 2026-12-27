"""Which Gumroad book each reel's free PDF points to (25 Dec 2026, owner).

Each series has 3-4 big books, each with its own title (never "Vol." or
numbers). A reel's comment PDF is about 80% real content on its topic and
ends with one "go deeper" page for the one book that covers it. The page is
left out until that book's gumroad_url is set to an https gumroad.com
address in config/books.json, so a PDF never carries a dead link.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

CONFIG = Path(__file__).resolve().parents[3] / "config" / "books.json"


def load(path: Path = CONFIG) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"books": {}, "routes": {}}


def book_for(topic: str, path: Path = CONFIG) -> str:
    """Book slug for a reel topic: by trap category, explainer, build-and-earn
    pillar, or the default book."""
    routes = load(path).get("routes", {})
    try:
        from content_platform import trap_series
        t = trap_series.by_title(topic)
        if t:
            if t.get("pillar") == "build_earn":
                return routes.get("build_earn", "")
            return routes.get("trap_category", {}).get(t.get("category", ""), routes.get("default", ""))
    except Exception:  # noqa: BLE001 - routing never blocks a PDF
        pass
    try:
        from content_platform import explainer
        e = explainer.by_title(topic)
        if e:
            return routes.get("build_earn" if e.get("pillar") == "build_earn" else "explainer", "")
    except Exception:  # noqa: BLE001
        pass
    return routes.get("default", "")


def live_url(book: dict) -> str | None:
    url = str(book.get("gumroad_url") or "").strip()
    host = urlparse(url).netloc.lower()
    ok = url.startswith("https://") and (host == "gumroad.com" or host.endswith(".gumroad.com"))
    return url if ok else None


def section(topic: str, path: Path = CONFIG) -> tuple[str, list[str]] | None:
    """The closing 'go deeper' page for this reel's book, or None until live."""
    slug = book_for(topic, path)
    book = load(path).get("books", {}).get(slug) or {}
    url = live_url(book)
    if not url:
        return None
    title = str(book.get("title") or "the full book").strip()
    return (f"Go deeper: {title}", [
        "This free guide gives you the core of it, ready to use today.",
        f"{title} is the full version. It adds:",
        *[f"- {a}" for a in book.get("adds", [])[:4]],
        f"Get it on Gumroad: {url}",
        "Start with the checklist and the steps here first. Get the book when you want every detail.",
    ])


def offer_for(topic: str, path: Path = CONFIG) -> tuple[dict | None, dict | None]:
    """(book, bundle) for the free guide's last pages (owner, 27 Dec 2026): the
    book this reel's topic belongs to, as the free guide draws it, and the
    series bundle that holds it, each only with a live Gumroad link."""
    data = load(path)
    slug = book_for(topic, path)
    raw = data.get("books", {}).get(slug) or {}
    url = live_url(raw)
    book = {"key": slug, "title": raw.get("title") or "Our full guides", "chapters": list(raw.get("chapters") or raw.get("adds") or []),
            "pages": raw.get("pages"), "price_inr": raw.get("price_inr") or 79,
            "url": url or "", "status": "live" if url else "planned", "inside_only": not raw.get("chapters")}
    bundle = None
    for b in (data.get("bundles") or {}).values():
        if slug in (b.get("books") or []) and live_url({"gumroad_url": b.get("url")}):
            bundle = {"title": b.get("title"), "url": b["url"], "status": "live", "books": b["books"],
                      "price_inr": b.get("price_inr") or 249}
    return book, bundle
