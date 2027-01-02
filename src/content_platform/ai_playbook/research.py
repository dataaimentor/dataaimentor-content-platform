"""Tools that are real today: seed list re-checked + fresh launches from the last days."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from typing import Any, Callable
from urllib.parse import urlparse

from content_platform.ai_playbook import CONFIG_PATH

UA = "Mozilla/5.0 (compatible; dataaimentor-content-bot/1.0)"
Fetch = Callable[[str], tuple[int, bytes]]

AI_WORDS = ("ai", "agent", "llm", "gpt", "model", "voice", "video", "automation", "rag",
            "copilot", "assistant", "gemini", "claude", "image")


def default_fetch(url: str, timeout: float = 15.0) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    tok = os.environ.get("GITHUB_TOKEN") if url.startswith("https://api.github.com/") else None
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(400_000)
    except urllib.error.HTTPError as exc:
        return exc.code, b""
    except Exception:  # noqa: BLE001 - unreachable counts as not checked
        return 0, b""


def load_config() -> dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def site_ok(status: int) -> bool:
    # 401/403 come from bot walls on live product sites (e.g. Cloudflare);
    # the domain still resolves and serves, so the product exists.
    return 200 <= status < 400 or status in (401, 403, 405, 429)


def domain(url: str) -> str:
    return (urlparse(url).hostname or "").removeprefix("www.")


def check_tools(tools: list[dict[str, Any]], fetch: Fetch = default_fetch) -> list[dict[str, Any]]:
    """Each tool with checked=True/False and the day it was checked."""
    today = date.today().isoformat()

    def one(t: dict[str, Any]) -> dict[str, Any]:
        status, _ = fetch(t["url"])
        return {**t, "status": status, "checked": site_ok(status), "checked_on": today,
                "domain": domain(t["url"])}

    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(one, tools))


def fresh_launches(fetch: Fetch = default_fetch, days: int = 4, limit: int = 8) -> list[dict[str, Any]]:
    """AI tools launched in the last few days that people noticed (HN Show HN points,
    GitHub stars). Only items with their own site or repo URL are kept."""
    since = int(time.time()) - days * 86400
    out: list[dict[str, Any]] = []
    hn = ("https://hn.algolia.com/api/v1/search_by_date?tags=show_hn&hitsPerPage=60"
          f"&numericFilters=created_at_i%3E{since},points%3E40")
    status, body = fetch(hn)
    if status == 200:
        for hit in json.loads(body or b"{}").get("hits", []):
            title = str(hit.get("title") or "").removeprefix("Show HN:").strip()
            url = str(hit.get("url") or "")
            if not url.startswith("https://") or not any(w in title.lower().split() or w in title.lower()
                                                         for w in AI_WORDS):
                continue
            name = title.split(" – ")[0].split(" - ")[0].split(":")[0].strip()[:40]
            out.append({"name": name, "url": url, "what": title[:140], "source": "Hacker News Show HN",
                        "proof": f"{hit.get('points')} points on Hacker News", "fresh": True,
                        "tags": ["new"]})
    cutoff = datetime.fromtimestamp(since, tz=timezone.utc).date().isoformat()
    gh = ("https://api.github.com/search/repositories?sort=stars&order=desc&per_page=20"
          f"&q=topic%3Aai+created%3A%3E{cutoff}+stars%3A%3E150")
    status, body = fetch(gh)
    if status == 200:
        for repo in json.loads(body or b"{}").get("items", []):
            if repo.get("fork") or not repo.get("description"):
                continue
            out.append({"name": str(repo["name"])[:40], "url": repo["html_url"],
                        "what": str(repo["description"])[:140], "source": "GitHub",
                        "proof": f"{repo.get('stargazers_count')} GitHub stars", "fresh": True,
                        "tags": ["new", "open-source"]})
    seen, uniq = set(), []
    for item in out:
        key = item["name"].lower()
        if key and key not in seen:
            seen.add(key)
            uniq.append(item)
    return uniq[:limit]


def todays_tools(fetch: Fetch = default_fetch) -> list[dict[str, Any]]:
    cfg = load_config()
    checked = [t for t in check_tools(cfg["tools"], fetch) if t["checked"]]
    try:
        fresh = check_tools(fresh_launches(fetch), fetch)
    except Exception:  # noqa: BLE001 - fresh launches are a bonus, not a blocker
        fresh = []
    return checked + [t for t in fresh if t["checked"]]
