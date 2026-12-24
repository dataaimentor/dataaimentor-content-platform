"""Per-Reel keyword + PDF lead magnets: derivation, caption, registry, poller resolution."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from content_platform.generators.caption_generator import CaptionGenerator
from content_platform.lead_magnet.catalog import LeadMagnetCatalog
from content_platform.lead_magnet.comment_poller import CommentKeywordPoller, StateFile
from content_platform.lead_magnet.per_reel import (
    create_per_reel_lead_magnet,
    derive_keyword,
    guides_pattern_url,
    load_registry,
    pdf_page_count,
    sanitise_keyword,
)

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
IG = "1784"

SPEC = {
    "content_id": "cnt-test1",
    "topic": "ROW_NUMBER vs RANK vs DENSE_RANK",
    "hook": "Used RANK? Your top 3 may have 4 rows.",
    "learning_objective": "Pick the right ranking function so ties never surprise you.",
    "scenes": [
        {"scene_type": "concept", "headline": "Ties", "body": "RANK skips numbers after ties.",
         "narration": "x", "duration_sec": 5},
        {"scene_type": "cta", "headline": "Comment RANK", "body": "Comment RANK for the PDF.",
         "narration": "x", "duration_sec": 3},
    ],
    "references": ["https://example.com/docs"],
}
BRIEF = {
    "topic": SPEC["topic"],
    "learning_objective": SPEC["learning_objective"],
    "technical_explanation": "ROW_NUMBER assigns a unique number to every row. "
                             "RANK gives ties the same rank and skips the next numbers. "
                             "DENSE_RANK gives ties the same rank without skipping.",
    "key_concepts": ["ROW_NUMBER uniqueness", "RANK tie skipping", "DENSE_RANK no gaps"],
    "practical_example": {
        "language": "sql",
        "code": "SELECT name, RANK() OVER (ORDER BY salary DESC) AS r FROM employees",
        "explanation": "Tied salaries share a rank.",
        "expected_output": "Two rows with r=1, next row r=3.",
    },
    "common_mistakes": ["Using RANK for top-3 and returning 4 rows when ties exist."],
    "official_references": [{"title": "Window functions", "url": "https://example.com/docs"}],
}


def test_keyword_derivation_is_specific():
    assert derive_keyword("ROW_NUMBER vs RANK vs DENSE_RANK") == "RANK"
    assert derive_keyword("How Transformers Work") == "TRANSFORMER"
    assert derive_keyword("Spark OOM Errors and Disk Spill") == "SPARKOOM"
    # Generic catalog keywords are never reused for a per-Reel offer.
    catalog_keywords = {g.keyword for g in LeadMagnetCatalog.load().guides}
    for topic in ("SQL Window Functions", "Kafka Consumer Lag", "Data Engineering Roadmap"):
        assert derive_keyword(topic) not in catalog_keywords


def test_keyword_sanitise_and_llm_suggestion():
    assert sanitise_keyword(" spark-oom! ") == "SPARKOOM"
    assert sanitise_keyword("x") is None
    assert sanitise_keyword("123abc") is None
    assert sanitise_keyword("a" * 20) == "A" * 12
    # Valid LLM suggestion wins; invalid one falls back to deterministic derivation.
    assert derive_keyword("Anything", suggested="WindowFx") == "WINDOWFX"
    assert derive_keyword("How Transformers Work", suggested="!!") == "TRANSFORMER"
    # Suggestion colliding with the generic catalog is skipped too.
    assert derive_keyword("How Transformers Work", suggested="SQL") == "TRANSFORMER"


def test_keyword_collision_digit_suffix():
    # Next distinctive candidate is preferred over a digit suffix...
    taken = {"RANK", "ROW", "ROWNUMBER", "NUMBER", "DENSE", "DENSERANK"}
    assert derive_keyword("ROW_NUMBER vs RANK vs DENSE_RANK", reserved=taken) == "ROWRANK"
    # ...and the suffix is the last resort when every candidate is taken.
    assert derive_keyword("Transformers", reserved={"TRANSFORMER"}) == "TRANSFORMER2"


def test_create_per_reel_pdf_registry_and_caption(tmp_path: Path):
    offer = create_per_reel_lead_magnet(SPEC, BRIEF, content_id="cnt-test1", root=tmp_path)
    assert offer["keyword"] == "RANK"
    assert offer["url"].endswith("/data/lead_magnet/pdfs/reel-rank.pdf")
    pdf = Path(offer["path"]).read_bytes()
    assert pdf.startswith(b"%PDF-")
    assert pdf_page_count(pdf) == offer["pages"] >= 5
    # premium PDF pages are images with an invisible text layer (searchable)
    assert b"Interview questions" in pdf and b"Mistakes to avoid" in pdf
    entries = load_registry(tmp_path / "data/lead_magnet/registry.json")
    assert entries == [{k: offer[k] for k in ("keyword", "url", "title", "pages", "content_id", "date")}]
    # Re-running for the same content_id replaces, never duplicates or re-keywords.
    again = create_per_reel_lead_magnet(SPEC, BRIEF, content_id="cnt-test1", root=tmp_path)
    assert again["keyword"] == "RANK"
    assert len(load_registry(tmp_path / "data/lead_magnet/registry.json")) == 1

    out = CaptionGenerator().generate(SPEC, category="SQL", per_reel=offer)
    first = out["caption"].splitlines()[2]
    assert first == (
        f"📘 Comment RANK and I'll DM you the free {offer['pages']}-page "
        "ROW_NUMBER vs RANK vs DENSE_RANK Guide PDF."
    )
    assert out["lead_magnet"]["keyword"] == "RANK"
    assert LeadMagnetCatalog.keyword_from_caption(out["caption"]) == "RANK"


def test_guides_pattern_url_is_strict():
    assert guides_pattern_url("ETLVELT") == "https://dataaimentor.github.io/guides/reel-etlvelt.pdf"
    assert guides_pattern_url("../etc") is None
    assert guides_pattern_url("ab") is None
    assert guides_pattern_url("has space") is None


def _ts(hours_ago: int) -> str:
    return (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%S+0000")


class _Sender:
    def __init__(self):
        self.sent = []

    def send_private_reply(self, comment_id, text):
        self.sent.append((comment_id, text))
        return {"message_id": f"m{comment_id}"}


def _poller(tmp_path, media, comments, sender, registry_path, url_check):
    def get(url):
        if "/media?" in url:
            return {"data": media}
        mid = url.split("/v27.0/")[1].split("/")[0]
        return {"data": comments.get(mid, [])}

    return CommentKeywordPoller(
        LeadMagnetCatalog.load(), StateFile(tmp_path / "s.json"), IG, get, sender,
        url_check=url_check, now=NOW, sleep_fn=lambda s: None, log=lambda m: None,
        registry_path=registry_path, follow_gate=False,
    )


def test_poller_resolves_registry_then_pattern_then_generic(tmp_path: Path):
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"version": "1.0", "entries": [{
        "keyword": "RANK", "url": "https://raw.example/reel-rank.pdf",
        "title": "ROW_NUMBER vs RANK Guide", "pages": 6,
        "content_id": "cnt-1", "date": "2026-12-18",
    }]}), encoding="utf-8")
    media = [
        {"id": "p1", "timestamp": _ts(5), "comments_count": 1,
         "caption": "📘 Comment RANK and I'll DM you the free 6-page ROW_NUMBER vs RANK Guide PDF."},
        {"id": "p2", "timestamp": _ts(5), "comments_count": 1,
         "caption": "📘 Comment ETLVELT and I'll DM you the free 8-page ETL vs ELT Guide PDF."},
        {"id": "p3", "timestamp": _ts(5), "comments_count": 1,
         "caption": "📘 Comment SQL and I'll DM you the free 20-page SQL for Data Engineers PDF."},
    ]
    comments = {p["id"]: [{"id": f"c{p['id']}", "text": kw, "timestamp": _ts(1),
                           "from": {"id": "u1"}}]
                for p, kw in zip(media, ("RANK", "ETLVELT", "SQL"))}
    sender = _Sender()
    # Only the guides pattern URL for ETLVELT exists; catalog Pages/raw also answer.
    poller = _poller(tmp_path, media, comments, sender, registry,
                     url_check=lambda u: "reel-etlvelt" in u or "guide-" in u)
    res = poller.run(send=True)
    assert res.sent == 3
    by_comment = dict(sender.sent)
    assert "raw.example/reel-rank.pdf" in by_comment["cp1"]
    assert "6-page ROW_NUMBER vs RANK Guide" in by_comment["cp1"]
    assert "https://dataaimentor.github.io/guides/reel-etlvelt.pdf" in by_comment["cp2"]
    assert "8-page ETL vs ELT Guide" in by_comment["cp2"]
    assert "SQL for Data Engineers" in by_comment["cp3"] and ".pdf" in by_comment["cp3"]


def test_poller_pattern_miss_falls_back_to_catalog(tmp_path: Path):
    media = [{"id": "p1", "timestamp": _ts(5), "comments_count": 1,
              "caption": "📘 Comment WINDOWFX and I'll DM you the free 6-page Window Functions Guide PDF.\n"
                         "📌 SQL Window Functions"}]
    comments = {"p1": [{"id": "c1", "text": "WINDOWFX", "timestamp": _ts(1), "from": {"id": "u1"}}]}
    sender = _Sender()
    poller = _poller(tmp_path, media, comments, sender, tmp_path / "missing.json",
                     url_check=lambda u: "guide-" in u)  # pattern 404s, catalog exists
    assert poller.run(send=True).sent == 1
    assert "SQL for Data Engineers" in sender.sent[0][1]
