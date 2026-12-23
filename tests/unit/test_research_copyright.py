"""Research/download + copyright QA rectify loop. Mock HTTP, no network."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import pytest

from content_platform.agent_channel.channel import AgentChannel
from content_platform.copyright_qa.checker import CopyrightQAAgent, licence_ok
from content_platform.copyright_qa.rectify import rectify_loop
from content_platform.research.net import FetchBlocked, fetch_url, validate_url
from content_platform.research.scout import ResearchScout, latest_briefs
from content_platform.research.search import web_search
from content_platform.research.store import ResearchStore

PUBLIC = lambda host: ["93.184.216.34"]  # noqa: E731


class FakeResp:
    def __init__(self, body, ctype="text/html", url=""):
        self._body, self.headers, self.status, self.url = body, {"Content-Type": ctype}, 200, url

    def read(self, n=-1):
        return self._body[:n] if n and n > 0 else self._body


def fake_opener(routes):
    def opener(url, timeout=15):
        for key, (body, ctype) in routes.items():
            if key in url:
                return FakeResp(body, ctype, url)
        raise OSError(f"no route {url}")
    return opener


# -- SSRF / fetch guards ----------------------------------------------------
@pytest.mark.parametrize("url", [
    "http://127.0.0.1/admin", "http://10.0.0.5/", "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data/", "http://[::1]/",
    "file:///etc/passwd", "https://user:pass@example.com/",
    "http://metadata.google.internal/", "http://host.local/",
])
def test_ssrf_blocked(url):
    with pytest.raises(FetchBlocked):
        validate_url(url, resolver=PUBLIC)


def test_fetch_ok_and_type_guard():
    opener = fake_opener({"example.com": (b"<html><title>T</title>hi</html>", "text/html")})
    got = fetch_url("https://example.com/", opener=opener, resolver=PUBLIC,
                    respect_robots=False, rate_limit_s=0)
    assert got["status"] == 200 and b"hi" in got["body"]
    bad = fake_opener({"example.com": (b"MZ", "application/x-msdownload")})
    with pytest.raises(FetchBlocked):
        fetch_url("https://example.com/x.exe", opener=bad, resolver=PUBLIC,
                  respect_robots=False, rate_limit_s=0)


# -- search + scout + channel sharing ----------------------------------------
DDG = b'''<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.python.org%2F3%2F">Python docs</a>
<a class="result__snippet">Python 3.13 is 25% faster in benchmarks.</a>'''
WIKI = json.dumps({"query": {"search": [{"title": "Apache Spark",
    "snippet": "Spark processes 100 TB datasets", "timestamp": "2026-01-01"}]}}).encode()
PAGE = b"<html><title>Docs</title><body><p>Benchmarks show 25% faster joins on 100 GB tables in production.</p></body></html>"


def test_web_search_and_brief_shared(tmp_path):
    opener = fake_opener({"duckduckgo": (DDG, "text/html"),
                          "wikipedia": (WIKI, "application/json"),
                          "docs.python.org": (PAGE, "text/html"),
                          "robots.txt": (b"User-agent: *\nAllow: /", "text/plain")})
    fetcher = lambda url, **kw: fetch_url(url, opener=opener, resolver=PUBLIC, rate_limit_s=0)  # noqa: E731
    found = web_search("spark speed", providers=["duckduckgo", "wikipedia"], fetcher=fetcher)
    assert found["results"] and found["results"][0]["credibility"] >= 0.85
    scout = ResearchScout(store=ResearchStore(tmp_path / "research"), fetcher=fetcher)
    brief = scout.research("spark speed")
    assert brief["citations"] and brief["findings"]
    channel = AgentChannel(tmp_path / "channel.jsonl")
    scout.share_to_channel(channel, brief)
    assert latest_briefs(channel)[0]["topic"] == "spark speed"
    assert channel.read_channel(mention="scriptwriter")


def test_download_asset_provenance_dedupe(tmp_path):
    opener = fake_opener({"openverse.org": (b"\xff\xd8img", "image/jpeg"),
                          "robots.txt": (b"User-agent: *\nAllow: /", "text/plain")})
    fetcher = lambda url, **kw: fetch_url(url, opener=opener, resolver=PUBLIC, rate_limit_s=0, **kw)  # noqa: E731
    store = ResearchStore(tmp_path / "research")
    rec = store.download_asset("https://openverse.org/cat.jpg", licence="CC-BY",
                               creator="A", fetcher=fetcher)
    assert rec["sha256"] and rec["licence"] == "CC-BY" and Path(rec["path"]).exists()
    assert store.download_asset("https://openverse.org/cat.jpg", fetcher=fetcher)["deduped"]
    with pytest.raises(ValueError):
        store.download_asset("https://openverse.org/evil.exe", fetcher=fetcher)


# -- copyright QA + rectify loop ----------------------------------------------
def test_licence_allowlist():
    assert licence_ok("CC-BY") and licence_ok("MIT") and licence_ok("CC0")
    assert not licence_ok("CC-BY-NC") and not licence_ok("") and not licence_ok(None)


def test_copyright_rectify_loop_via_channel(tmp_path):
    copied = "the quick brown fox jumps over the lazy dog near riverbank"
    searcher = lambda q, limit=5: {"results": [  # noqa: E731
        {"title": "Original", "url": "https://example.com/orig",
         "snippet": copied, "source": "duckduckgo", "credibility": 0.5}]}
    reel = {"script_text": f"Intro original line. {copied} today.",
            "caption": "Comment SPARK for PDF",
            "assets": [{"kind": "image", "path": "nike-logo.png",
                        "licence": "PROPRIETARY"}],
            "music": {"licence": "ALL RIGHTS RESERVED"}}
    channel = AgentChannel(tmp_path / "channel.jsonl")
    out = rectify_loop(reel, channel=channel,
                       checker=CopyrightQAAgent(searcher=searcher))
    assert out["status"] == "rectified"  # never killed
    assert copied not in out["reel"]["script_text"]
    assert out["reel"]["music"]["licence"] == "PROCEDURAL"
    tasks = channel.open_tasks()
    owners = {t["owner"] for t in tasks}
    assert {"scriptwriter", "visual_director", "voice_agent"} <= owners


def test_copyright_clean_pass_and_escalation(tmp_path):
    clean = {"script_text": "Original short line.", "caption": "hi",
             "assets": [{"kind": "image", "path": "a.jpg", "licence": "CC0"}],
             "phrase_search": False}
    assert rectify_loop(clean, checker=CopyrightQAAgent(searcher=lambda q, limit=5: {"results": []}))["status"] == "pass"
    # Unfixable: rectifier does nothing -> escalate CEO after max rounds
    bad = {"script_text": "x", "assets": [{"kind": "image", "path": "b.jpg",
                                          "licence": "PROPRIETARY"}],
           "phrase_search": False}
    channel = AgentChannel(tmp_path / "c.jsonl")
    out = rectify_loop(bad, channel=channel, max_rounds=2,
                       checker=CopyrightQAAgent(searcher=lambda q, limit=5: {"results": []}),
                       rectifiers={"visual_director": lambda r, i: r})
    assert out["status"] == "escalated"
    assert any(t["owner"] == "ceo" for t in channel.open_tasks())


def test_mcp_tools_registered():
    from content_platform.integrations.mcp_agent_server import TOOLS, call_tool
    names = {t["name"] for t in TOOLS}
    assert {"research_tool", "copyright_tool"} <= names
    out = call_tool("copyright_tool", {"tool": "copyright_check", "arguments": {
        "reel": {"script_text": "original", "phrase_search": False, "assets": []}}})
    assert out["ok"] is True
