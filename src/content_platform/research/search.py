"""Free/no-key web search providers for research + copyright QA agents.

Providers (all free, no API key, no paid tokens): DuckDuckGo HTML,
Wikipedia, Openverse (CC assets), GitHub search, arXiv, RSS/Atom feeds.
Every result carries source + credibility score; freshness from dates
when the provider exposes them. Network goes through net.fetch_url
guards; tests inject a fake fetcher.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from typing import Any, Callable

from .net import fetch_url

Fetcher = Callable[..., dict[str, Any]]

CREDIBLE_DOMAINS = {
    "wikipedia.org": 0.85, "arxiv.org": 0.95, "github.com": 0.8,
    "openverse.org": 0.9, "wikimedia.org": 0.9, "docs.python.org": 0.95,
    "developer.mozilla.org": 0.95, "aws.amazon.com": 0.9,
    "cloud.google.com": 0.9, "learn.microsoft.com": 0.9,
    "databricks.com": 0.85, "snowflake.com": 0.85, "apache.org": 0.9,
    "pytorch.org": 0.9, "tensorflow.org": 0.9, "huggingface.co": 0.8,
    "nature.com": 0.95, "acm.org": 0.95, "ieee.org": 0.95,
}
LOW_CREDIBILITY = ("medium.com", "quora.com", "reddit.com", "pinterest.")


def credibility(url: str) -> float:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    for domain, score in CREDIBLE_DOMAINS.items():
        if host == domain or host.endswith("." + domain):
            return score
    if any(d in host for d in LOW_CREDIBILITY):
        return 0.35
    if host.endswith((".gov", ".edu")):
        return 0.9
    return 0.55


def _result(title: str, url: str, snippet: str, source: str,
            published: str | None = None, licence: str | None = None) -> dict[str, Any]:
    return {"title": title.strip()[:300], "url": url,
            "snippet": re.sub(r"\s+", " ", snippet or "").strip()[:600],
            "source": source, "credibility": credibility(url),
            "published": published, "licence": licence}


class _DDGParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.results: list[dict[str, str]] = []
        self._cur: dict[str, str] | None = None
        self._field: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "")
        if tag == "a" and "result__a" in cls:
            href = a.get("href", "")
            m = re.search(r"uddg=([^&]+)", href)
            url = urllib.parse.unquote(m.group(1)) if m else href
            self._cur = {"title": "", "url": url, "snippet": ""}
            self._field = "title"
        elif tag == "a" and "result__snippet" in cls and self._cur is not None:
            self._field = "snippet"

    def handle_data(self, data):
        if self._cur is not None and self._field:
            self._cur[self._field] += data

    def handle_endtag(self, tag):
        if tag == "a" and self._field == "snippet" and self._cur is not None:
            self.results.append(self._cur)
            self._cur, self._field = None, None
        elif tag == "a":
            self._field = None


def _get(fetcher: Fetcher, url: str) -> bytes:
    return fetcher(url)["body"]


def search_duckduckgo(query: str, limit: int = 8, fetcher: Fetcher = fetch_url):
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote_plus(query)
    parser = _DDGParser()
    parser.feed(_get(fetcher, url).decode("utf-8", "replace"))
    return [_result(r["title"], r["url"], r["snippet"], "duckduckgo")
            for r in parser.results[:limit] if r["url"].startswith("http")]


def search_wikipedia(query: str, limit: int = 5, fetcher: Fetcher = fetch_url):
    url = ("https://en.wikipedia.org/w/api.php?action=query&list=search"
           "&format=json&srlimit=%d&srsearch=%s"
           % (limit, urllib.parse.quote_plus(query)))
    data = json.loads(_get(fetcher, url))
    out = []
    for hit in data.get("query", {}).get("search", []):
        title = hit.get("title", "")
        out.append(_result(title,
                           "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
                           re.sub(r"<[^>]+>", "", hit.get("snippet", "")),
                           "wikipedia", published=hit.get("timestamp"),
                           licence="CC BY-SA 4.0"))
    return out


def search_openverse(query: str, limit: int = 8, fetcher: Fetcher = fetch_url,
                     media: str = "images"):
    url = ("https://api.openverse.org/v1/%s/?q=%s&page_size=%d"
           "&license_type=all&filter_dead=false"
           % (media, urllib.parse.quote_plus(query), limit))
    data = json.loads(_get(fetcher, url))
    out = []
    for hit in data.get("results", []):
        out.append(_result(hit.get("title") or query,
                           hit.get("foreign_landing_url") or hit.get("url", ""),
                           f"creator={hit.get('creator')} licence={hit.get('license')} "
                           f"asset={hit.get('url')}",
                           "openverse", licence=(hit.get("license") or "").upper()))
    return out


def search_github(query: str, limit: int = 5, fetcher: Fetcher = fetch_url):
    url = ("https://api.github.com/search/repositories?q=%s&per_page=%d"
           % (urllib.parse.quote_plus(query), limit))
    data = json.loads(_get(fetcher, url))
    return [_result(h.get("full_name", ""), h.get("html_url", ""),
                    h.get("description") or "", "github",
                    published=h.get("pushed_at"),
                    licence=((h.get("license") or {}).get("spdx_id")))
            for h in data.get("items", [])]


def search_arxiv(query: str, limit: int = 5, fetcher: Fetcher = fetch_url):
    url = ("https://export.arxiv.org/api/query?search_query=all:%s"
           "&start=0&max_results=%d&sortBy=relevance&sortOrder=descending"
           % (urllib.parse.quote_plus('"' + query + '"'), limit))
    root = ET.fromstring(_get(fetcher, url))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for entry in root.findall("a:entry", ns):
        title = entry.findtext("a:title", "", ns)
        link = entry.findtext("a:id", "", ns)
        out.append(_result(title, link, entry.findtext("a:summary", "", ns),
                           "arxiv", published=entry.findtext("a:published", None, ns)))
    return out


def fetch_rss(feed_url: str, limit: int = 10, fetcher: Fetcher = fetch_url):
    root = ET.fromstring(_get(fetcher, feed_url))
    out = []
    for item in root.iter("item"):
        out.append(_result(item.findtext("title", ""), item.findtext("link", ""),
                           item.findtext("description", ""), "rss",
                           published=item.findtext("pubDate")))
        if len(out) >= limit:
            break
    if not out:  # Atom
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("a:entry", ns)[:limit]:
            link = entry.find("a:link", ns)
            out.append(_result(entry.findtext("a:title", "", ns),
                               link.get("href", "") if link is not None else "",
                               entry.findtext("a:summary", "", ns), "rss",
                               published=entry.findtext("a:updated", None, ns)))
    return out


PROVIDERS: dict[str, Callable[..., list[dict[str, Any]]]] = {
    "duckduckgo": search_duckduckgo, "wikipedia": search_wikipedia,
    "openverse": search_openverse, "github": search_github,
    "arxiv": search_arxiv,
}


def web_search(query: str, limit: int = 10,
               providers: list[str] | None = None,
               fetcher: Fetcher = fetch_url) -> dict[str, Any]:
    """Multi-provider search, deduped by URL, credibility-ranked."""
    names = providers or ["duckduckgo", "wikipedia", "github", "arxiv"]
    seen: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}
    for name in names:
        fn = PROVIDERS.get(name)
        if fn is None:
            errors[name] = "unknown provider"
            continue
        try:
            for hit in fn(query, limit=max(3, limit // 2), fetcher=fetcher):
                if hit["url"] and hit["url"] not in seen:
                    seen[hit["url"]] = hit
        except Exception as exc:  # one provider down never kills research
            errors[name] = str(exc)[:300]
    results = sorted(seen.values(), key=lambda r: -r["credibility"])[:limit]
    return {"query": query, "results": results, "errors": errors,
            "providers": names}
