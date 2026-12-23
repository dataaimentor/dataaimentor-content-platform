"""Poster design department: tools, maker/critic loop, MCP registry.

Free/open-source only; optional tesseract/rembg/Openverse paths are
tested for graceful unavailability (mocked), never for live services.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from urllib.error import URLError

import pytest
from PIL import Image

from content_platform.poster_design import (
    COVER_STYLES, TOOLS, PosterCriticAgent, PosterMakerAgent, asset_search,
    call_tool, design_poster, font_catalog, icon_catalog, ocr_check,
    palette_contrast, remove_background, render_poster, suggest_palette,
    thumbnail_score,
)
from content_platform.poster_design import tools

ROOT = Path(__file__).resolve().parents[2]
SPEC = {"hook": "Your SQL joins are lying to you", "keyword": "JOINS",
        "style": "icon", "icon": "database"}


# ---------------------------------------------------------------- contrast

def test_contrast_known_values():
    assert palette_contrast("#000000", "#ffffff")["ratio"] == 21.0
    assert palette_contrast("#ffffff", "#ffffff")["ratio"] == 1.0
    assert palette_contrast("#000", "#fff")["pass"] is True
    grey = palette_contrast("#777777", "#ffffff")  # WCAG textbook ~4.48
    assert grey["ratio"] == pytest.approx(4.48, abs=0.01)
    assert grey["pass"] is False and grey["aa_large"] is True
    assert palette_contrast({"fg": "#000000", "bg": "#ffffff"})["ratio"] == 21.0
    with pytest.raises(ValueError):
        palette_contrast("not-a-colour", "#ffffff")


@pytest.mark.parametrize("seed", ["sql joins", "kafka", "dbt models", "x",
                                  "another topic entirely", ""])
def test_suggest_palette_deterministic_and_passes(seed):
    palette = suggest_palette(seed)
    assert palette == suggest_palette(seed)  # deterministic
    assert palette_contrast(palette["foreground"],
                            palette["background"])["pass"] is True
    assert palette_contrast(palette["accent"],
                            palette["background"])["ratio"] >= 4.5
    json.dumps(palette)  # JSON-serialisable


# ---------------------------------------------------------------- catalogues

def test_font_catalog_ofl_no_download():
    catalog = font_catalog()
    assert catalog["available"] and catalog["count"] >= 10
    assert catalog["download_required"] is False
    for font in catalog["fonts"]:
        assert font["licence"] == "OFL-1.1" and font["weights"]
        assert isinstance(font["cached"], bool)
    assert font_catalog("inter")["fonts"][0]["name"] == "Inter"


def test_icon_catalog_svg_and_query():
    catalog = icon_catalog()
    assert catalog["count"] >= 12
    for icon in catalog["icons"]:
        assert icon["svg"].startswith("<svg") and icon["path"] in icon["svg"]
    hits = icon_catalog("database")["icons"]
    assert [icon["name"] for icon in hits] == ["database"]
    assert icon_catalog("no-such-icon-zzz")["count"] == 0


# ---------------------------------------------------------------- rendering

@pytest.mark.parametrize("style,extra", [
    ("icon", {"icon": "database"}),
    ("stat", {"stat": "10x", "stat_label": "faster queries"}),
    ("versus", {"left": "SELECT *", "right": "INDEXED"}),
    ("question", {}),
    ("warning", {}),
    ("number", {"number": "42"}),  # alias of stat
])
def test_render_each_style_1080x1920(tmp_path, style, extra):
    out = tmp_path / f"{style}.png"
    meta = render_poster({**SPEC, "style": style, **extra}, out)
    assert out.is_file()
    with Image.open(out) as image:
        assert image.size == (1080, 1920)
    assert meta["width"] == 1080 and meta["height"] == 1920
    assert meta["style"] in COVER_STYLES
    assert meta["contrast"] >= 4.5 and meta["contrast_pass"] is True
    assert meta["hook_chars"] == len(SPEC["hook"]) <= 46
    assert meta["safe_zones"] == {"top": 210, "bottom": 360, "sides": 64}
    assert meta["keyword"] == "JOINS" and meta["handle"] == "@dataaimentor"
    json.dumps(meta)


def test_render_hook_too_long_rejected(tmp_path):
    with pytest.raises(ValueError, match="46"):
        render_poster({**SPEC, "hook": "x " * 30}, tmp_path / "long.png")
    with pytest.raises(ValueError):
        render_poster({**SPEC, "hook": "  "}, tmp_path / "empty.png")
    with pytest.raises(ValueError):
        render_poster({**SPEC, "style": "slideshow"}, tmp_path / "bad.png")


def test_render_autocorrects_low_contrast_palette(tmp_path):
    meta = render_poster(
        {**SPEC, "palette": {"background": "#888888",
                             "foreground": "#999999", "accent": "#777777"}},
        tmp_path / "fixed.png")
    assert meta["palette_adjusted"] is True
    assert meta["contrast"] >= 4.5


# ---------------------------------------------------------------- scoring

def test_thumbnail_score_range_and_blank_is_worse(tmp_path):
    meta = render_poster(SPEC, tmp_path / "poster.png")
    scored = thumbnail_score(meta["path"])
    assert scored["available"] and 0 <= scored["score"] <= 100
    assert set(scored["downscales"]) == {"270x480", "135x240"}
    assert isinstance(scored["issues"], list)
    blank = tmp_path / "blank.png"
    Image.new("RGB", (1080, 1920), "#101010").save(blank)
    blank_scored = thumbnail_score(blank)
    assert blank_scored["score"] < scored["score"]
    assert blank_scored["issues"]
    assert thumbnail_score(tmp_path / "missing.png")["available"] is False


def test_ocr_and_rembg_graceful_unavailable(tmp_path, monkeypatch):
    meta = render_poster(SPEC, tmp_path / "poster.png")
    monkeypatch.setattr(tools.shutil, "which", lambda _name: None)
    ocr = ocr_check(meta["path"], ["SQL", "JOINS"])
    assert ocr["available"] is False and ocr["missing"] == ["SQL", "JOINS"]
    monkeypatch.setitem(sys.modules, "rembg", None)  # force ImportError
    removed = remove_background(meta["path"], tmp_path / "cut.png")
    assert removed["available"] is False and "rembg" in removed["reason"]


# ---------------------------------------------------------------- Openverse

class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def test_asset_search_filters_licences(monkeypatch):
    payload = {"results": [
        {"title": "DB", "url": "https://example.org/db.jpg",
         "license": "cc0", "creator": "Ann"},
        {"title": "Chart", "url": "https://example.org/c.jpg",
         "license": "by", "creator": "Bob",
         "foreign_landing_url": "https://example.org/chart"},
        {"title": "Nope", "url": "https://example.org/n.jpg",
         "license": "by-nc", "creator": "Cat"},
    ]}

    def fake_urlopen(request, timeout=None):
        assert "api.openverse.org" in request.full_url
        assert timeout
        return _FakeResponse(json.dumps(payload).encode())

    monkeypatch.setattr(tools, "urlopen", fake_urlopen)
    found = asset_search("database", limit=5)
    assert found["available"] and found["count"] == 2
    assert [r["licence"] for r in found["results"]] == ["cc0", "by"]
    assert found["results"][0]["creator"] == "Ann"


def test_asset_search_offline_safe(monkeypatch):
    def boom(request, timeout=None):
        raise URLError("no network in test")

    monkeypatch.setattr(tools, "urlopen", boom)
    found = asset_search("database")
    assert found["available"] is False and found["results"] == []


# ---------------------------------------------------------------- agents/MCP

def test_maker_critic_loop_improves_and_accepts(tmp_path):
    out = tmp_path / "poster.png"
    report = design_poster(
        {"hook": "This extremely long hook about data pipelines will "
                 "never fit a one second poster frame",
         "keyword": "PIPELINE", "style": "icon", "icon": "layers"}, out)
    assert out.is_file()
    assert report["revision_count"] <= 3
    assert report["accepted"] is True and report["score"] >= 70
    scores = [r["score"] for r in report["revisions"]]
    assert scores[-1] > scores[0]  # loop improved on the bad first draft
    assert report["best"]["meta"]["hook_chars"] <= 46
    json.dumps(report)


def test_maker_critic_accepts_good_spec_first_try(tmp_path):
    maker, critic = PosterMakerAgent(), PosterCriticAgent()
    made = maker.make(SPEC, tmp_path / "good.png")
    verdict = critic.critique(made["spec"], made["meta"])
    assert verdict["accepted"] is True and verdict["score"] >= 70
    assert verdict["breakdown"]["contrast"] == 15.0
    report = maker.run(SPEC, tmp_path / "loop.png")
    assert report["accepted"] and report["revision_count"] == 1
    assert all(ref["exists"] for ref in report["prompts"] + report["skills"])


def test_critic_flags_missing_keyword_and_long_hook():
    verdict = PosterCriticAgent().critique(
        {"hook": "word " * 12, "handle": "@someoneelse"})
    assert verdict["accepted"] is False
    assert any("46" in issue for issue in verdict["issues"])
    assert any("keyword" in issue for issue in verdict["issues"])


def test_tools_registry_and_dispatcher(tmp_path):
    names = [tool["name"] for tool in TOOLS]
    assert names == ["palette_contrast", "suggest_palette", "font_catalog",
                     "icon_catalog", "render_poster", "thumbnail_score",
                     "ocr_check", "asset_search", "remove_background"]
    for tool in TOOLS:
        assert tool["description"] and tool["inputSchema"]["type"] == "object"
    assert call_tool("palette_contrast",
                     {"fg": "#000000", "bg": "#ffffff"})["ratio"] == 21.0
    meta = call_tool("render_poster",
                     {"spec": SPEC, "out_path": str(tmp_path / "mcp.png")})
    assert meta["ok"] and Path(meta["path"]).is_file()
    assert call_tool("thumbnail_score",
                     {"image_path": meta["path"]})["score"] >= 0
    assert call_tool("unknown_tool")["ok"] is False
    assert call_tool("render_poster",
                     {"spec": {**SPEC, "hook": "x " * 30},
                      "out_path": str(tmp_path / "x.png")})["ok"] is False


def test_skills_and_prompts_exist_with_rules():
    for relative in ("skills/poster-design/SKILL.md",
                     "skills/poster-critique/SKILL.md",
                     "prompts/poster_maker.md", "prompts/poster_critic.md"):
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert "46" in text and "keyword" in text.lower(), relative
        assert "210" in text and "360" in text, relative
