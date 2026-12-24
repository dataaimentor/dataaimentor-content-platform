"""Premium comment-keyword PDF (25 Dec 2026): carousel-shaped pages with our
logo, follow line on the cover and closing page, and trap PDFs with real,
checked SQL first."""
from __future__ import annotations

import pathlib
import re

from content_platform.lead_magnet import premium_pdf as pp
from content_platform.lead_magnet.per_reel import (
    create_per_reel_lead_magnet, pdf_page_count, render_guide_pdf)
from content_platform import trap_series as ts

SECTIONS = [("Why this matters", ["Ties change your top 3.", "- RANK: skips after ties"]),
            ("Worked example", ["Run this:", "    SELECT 1;", "Expected output: 1"]),
            ("At a glance", ["A | B | C", "1 | 2 | 3"]),
            ("Interview questions", ["Q: Explain RANK."])]


def test_premium_pdf_is_valid_and_small():
    pdf = pp.build_premium_pdf("SQL RANK Guide", "RANK", SECTIONS, category="SQL")
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    n = pdf_page_count(pdf)
    assert n >= 4                       # cover + contents + body + closing
    assert len(pdf) / n < 200_000       # crisp but small enough for a DM link
    assert b"/MediaBox [0 0 648.00 810.00]" in pdf   # 4:5 carousel page


def test_cover_and_closing_carry_logo_and_follow_line():
    cover = pp.cover("SQL RANK Guide", "RANK", "SQL", "Ties change your top 3.",
                     ["RANK", "DENSE_RANK"], 10, 4)
    closing = pp.closing("RANK", 10)
    assert cover.size == closing.size == (pp._s(1080), pp._s(1350))
    assert pp.LOGO.exists()
    assert [a[0] for a in pp.FOLLOW_ACCOUNTS] == ["@dataaimentor", "@dataainews"]
    assert pp.FOLLOW_ACCOUNTS[0][2] == pp.INSTAGRAM_URL


def test_symbols_without_glyphs_are_removed():
    secs = list(pp.blocks([("X", ["- ✓ Kept: a", "- ✗ Lost: b"])]))
    assert secs[0][1] == [("bullet", "Kept: a"), ("bullet", "Lost: b")]


def test_classic_switch(monkeypatch):
    monkeypatch.setenv("PDF_STYLE", "classic")
    assert b"Helvetica-Bold" in render_guide_pdf("G", "K", SECTIONS)
    monkeypatch.setenv("PDF_STYLE", "premium")
    premium = render_guide_pdf("G", "K", SECTIONS)
    assert b"/Subtype /Image /Width 1620" in premium and b"3 Tr" in premium


def test_trap_pdf_starts_with_checked_sql(tmp_path):
    trap = ts.load()[0]
    spec = {"topic": trap["title"], "hook": trap["hook"], "scenes": []}
    brief = {"topic": trap["title"], "key_concepts": ["BETWEEN", "Timestamps"]}
    offer = create_per_reel_lead_magnet(spec, brief, content_id="t", keyword=trap["keyword"],
                                        root=tmp_path)
    assert offer["title"] == f"{trap['title']} Guide"
    assert pathlib.Path(offer["path"]).exists() and offer["pages"] >= 5
    heads = [h for h, _ in ts.pdf_sections(trap)]
    assert heads[1:] == ["Run it yourself", "What goes wrong", "The fix", "The proof", "Remember"]
    bug, fix = ts.prove(trap)
    proof = dict(ts.pdf_sections(trap))["The proof"]
    assert any(f"| {bug} |" in ln for ln in proof) and any(f"| {fix} |" in ln for ln in proof)


def test_each_pdf_gets_its_own_look_and_links():
    looks = {(t["name"], t["hero"], t["backdrop"])
             for t in (pp.pick_theme(f"SQLTRAP{i}|g") for i in range(1, 13))}
    assert len(looks) >= 6                       # varied, not one look for all
    assert pp.pick_theme("RANK|g") == pp.pick_theme("RANK|g")   # stable per guide
    pdf = pp.build_premium_pdf("SQL RANK Guide", "RANK", SECTIONS, category="SQL")
    assert pdf.count(b"/URI (https://www.instagram.com/dataaimentor/)") >= 3
    assert b"/Subtype /Link" in pdf
    for name, dark, acc, soft, deep in pp.THEMES:     # deep accent readable on white
        lum = lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]  # noqa: E731
        assert lum(deep) < 150, name
