"""Tests for the handbook_carousel archetype (generator + renderer).

The handbook previews the actual per-Reel keyword PDF: cover hook, contents
with PDF page numbers, one preview per PDF section, production checklist,
final keyword CTA slide; caption keyword on line 1, <=5 hashtags.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from PIL import Image

from content_platform.core.state_manager import StateManager
from content_platform.generators.carousel_generator import CarouselGenerator
from content_platform.lead_magnet.per_reel import build_pdf, pdf_page_count, pdf_sections
from content_platform.renderers.carousel_renderer import CarouselRenderer

REPO_ROOT = Path(__file__).resolve().parents[2]


def _brief() -> dict:
    return {
        "topic": "ROW_NUMBER vs RANK vs DENSE_RANK",
        "category": "SQL",
        "difficulty": "intermediate",
        "learning_objective": "Pick the right ranking function when ties exist in top-N queries.",
        "technical_explanation": (
            "ROW_NUMBER assigns a unique number to every row, even when values tie. "
            "RANK gives tied rows the same rank and then skips numbers. "
            "DENSE_RANK gives tied rows the same rank without skipping. "
            "Filtering on rank <= 3 therefore returns different row counts per function."
        ),
        "key_concepts": [
            "ROW_NUMBER: unique per row, ties broken arbitrarily",
            "RANK: shared rank, gaps after ties",
            "DENSE_RANK: shared rank, no gaps",
            "PARTITION BY restarts numbering per group",
            "ORDER BY inside OVER() defines the ranking",
        ],
        "practical_example": {
            "language": "sql",
            "explanation": "Rank orders per customer and keep the top 3.",
            "code": (
                "SELECT customer_id, order_id,\n"
                "       RANK() OVER (PARTITION BY customer_id\n"
                "                    ORDER BY amount DESC) AS rnk\n"
                "FROM orders\n"
                "QUALIFY rnk <= 3;"
            ),
            "expected_output": "Tied 3rd-place orders both appear, so a customer can have 4 rows.",
        },
        "common_mistakes": [
            "Using RANK for top-N and shipping duplicate rows to the dashboard",
            "Forgetting PARTITION BY, ranking across all customers at once",
            "Ordering by a non-deterministic column with ROW_NUMBER",
            "Filtering in WHERE instead of a subquery or QUALIFY",
        ],
        "version_caveats": ["QUALIFY is Snowflake/BigQuery syntax; use a subquery elsewhere."],
        "official_references": [
            {"title": "PostgreSQL window functions",
             "url": "https://www.postgresql.org/docs/current/functions-window.html"},
        ],
    }


def _generator(tmp_path: Path) -> CarouselGenerator:
    return CarouselGenerator(StateManager(data_dir=tmp_path, schemas_dir=REPO_ROOT / "schemas"))


def _handbook(tmp_path: Path, **kwargs) -> dict:
    kwargs.setdefault("keyword", "RANK")
    kwargs.setdefault("spec", {"topic": _brief()["topic"],
                               "hook": "Used RANK? Your top 3 may have 4 rows."})
    return _generator(tmp_path).generate_handbook("cnt-hb-1", _brief(), **kwargs)


def test_handbook_structure_and_caption_contract(tmp_path: Path) -> None:
    spec = _handbook(tmp_path)
    slides = spec["slides"]
    types = [s["slide_type"] for s in slides]

    assert spec["archetype"] == "handbook_carousel"
    assert 8 <= len(slides) <= 20
    assert types[0] == "cover"
    assert types[1] == "contents"
    assert types[-2] == "checklist"
    assert types[-1] == "cta"
    assert types.count("preview") >= 4

    cover = slides[0]
    assert cover["title"] == "Used RANK? Your top 3 may have 4 rows."
    assert cover["keyword"] == "RANK"
    assert "HANDBOOK" in cover["badge"]

    # Contents mirrors the PDF sections, with ascending PDF page numbers.
    contents = slides[1]["bullets"]
    assert len(contents) == len(spec["pdf"]["sections"])
    pages = [int(re.search(r"p\. (\d+)$", entry).group(1)) for entry in contents]
    assert pages == sorted(pages)
    assert pages[0] == 3  # PDF p.1 cover, p.2 contents
    assert pages[-1] <= spec["pdf"]["pages"]

    # Every non-checklist PDF section is previewed exactly by title.
    previewed = [t for s in slides if s["slide_type"] == "preview"
                 for t in s["section_titles"]]
    expected = [s["title"] for s in spec["pdf"]["sections"]
                if "checklist" not in s["title"].lower()]
    assert previewed == expected
    worked = next(s for s in slides if s.get("code"))
    assert "RANK() OVER" in worked["code"]
    assert worked["language"] == "sql"

    checklist = slides[-2]
    assert checklist["bullets"]
    assert all("[ ]" not in b for b in checklist["bullets"])

    cta = slides[-1]
    assert cta["title"] == "Comment RANK"
    assert "RANK" in cta["bullets"][0]

    caption_lines = spec["caption"].splitlines()
    assert caption_lines[0] == (
        f"📘 Comment RANK and I'll DM you the free "
        f"{spec['pdf']['pages']}-page ROW_NUMBER vs RANK vs DENSE_RANK Guide PDF."
    )
    assert spec["cta"] == caption_lines[0]
    assert "Used RANK?" in spec["caption"]
    assert len(re.findall(r"#\w+", spec["caption"])) <= 5
    assert spec["lead_magnet"]["keyword"] == "RANK"


def test_handbook_mirrors_actual_pdf_sections_and_pages(tmp_path: Path) -> None:
    brief = _brief()
    reel_spec = {"topic": brief["topic"], "hook": "Used RANK? Your top 3 may have 4 rows."}
    sections = pdf_sections(reel_spec, brief)
    actual_pages = pdf_page_count(build_pdf("Ranking Guide", "RANK", sections))
    spec = _generator(tmp_path).generate_handbook(
        "cnt-hb-2", brief, spec=reel_spec, sections=sections,
        pdf_offer={"keyword": "RANK", "title": "Ranking Guide",
                   "pages": actual_pages, "url": "https://example.com/reel-rank.pdf"},
    )
    assert spec["pdf"]["pages"] == actual_pages
    assert f"{actual_pages}-page Ranking Guide PDF" in spec["caption"].splitlines()[0]
    assert [s["title"] for s in spec["pdf"]["sections"]] == [t for t, _ in sections]
    assert spec["lead_magnet"]["url"] == "https://example.com/reel-rank.pdf"


@pytest.mark.parametrize("target", [8, 10, 12, 16, 20])
def test_handbook_target_slide_counts(tmp_path: Path, target: int) -> None:
    spec = _handbook(tmp_path, target_slides=target)
    assert len(spec["slides"]) == target
    assert spec["slides"][-1]["slide_type"] == "cta"


def test_handbook_target_clamped_to_instagram_limits(tmp_path: Path) -> None:
    assert len(_handbook(tmp_path, target_slides=99)["slides"]) == 20
    assert len(_handbook(tmp_path, target_slides=3)["slides"]) == 8


def test_handbook_many_sections_merge_but_contents_lists_all(tmp_path: Path) -> None:
    sections = [
        (f"Section {i}", [f"Point {i}.1 about the topic.", f"Point {i}.2 with detail."])
        for i in range(1, 13)
    ] + [("Production checklist", ["- [ ] Ship it.", "- [ ] Monitor it."])]
    spec = _generator(tmp_path).generate_handbook(
        "cnt-hb-3", _brief(), keyword="RANK", sections=sections, target_slides=8)
    assert len(spec["slides"]) == 8
    contents = [b for s in spec["slides"] if s["slide_type"] == "contents"
                for b in s["bullets"]]
    assert len(contents) == 13
    previewed = [t for s in spec["slides"] if s["slide_type"] == "preview"
                 for t in s["section_titles"]]
    assert previewed == [f"Section {i}" for i in range(1, 13)]


def test_handbook_sparse_brief_still_reaches_eight_slides(tmp_path: Path) -> None:
    brief = {
        "topic": "Kafka Consumer Lag Explained",
        "category": "Data Engineering",
        "difficulty": "beginner",
        "learning_objective": "Measure consumer lag and scale before dashboards go stale.",
    }
    spec = _generator(tmp_path).generate_handbook("cnt-hb-4", brief, keyword="LAG")
    assert 8 <= len(spec["slides"]) <= 20
    assert spec["slides"][-1]["title"] == "Comment LAG"
    assert len(re.findall(r"#\w+", spec["caption"])) <= 5


def test_handbook_keyword_rules(tmp_path: Path) -> None:
    gen = _generator(tmp_path)
    with pytest.raises(ValueError, match="mismatch"):
        gen.generate_handbook("c1", _brief(), keyword="RANK",
                              pdf_offer={"keyword": "DENSE", "title": "T", "pages": 5})
    with pytest.raises(ValueError, match="Invalid handbook keyword"):
        gen.generate_handbook("c2", _brief(), keyword="!!")
    derived = gen.generate_handbook("c3", _brief())
    assert re.fullmatch(r"[A-Z][A-Z0-9]{2,11}", derived["keyword"])
    assert derived["slides"][-1]["title"] == f"Comment {derived['keyword']}"


def test_generate_dispatch_and_legacy_unchanged(tmp_path: Path) -> None:
    gen = _generator(tmp_path)
    handbook = gen.generate("cnt-hb-5", _brief(), archetype="handbook_carousel",
                            keyword="RANK")
    assert handbook["archetype"] == "handbook_carousel"
    assert 8 <= len(handbook["slides"]) <= 20

    legacy = gen.generate("cnt-legacy", _brief())  # schema-validated 5-7 slides
    assert 4 <= len(legacy["slides"]) <= 10
    assert "archetype" not in legacy
    with pytest.raises(ValueError, match="Unknown carousel archetype"):
        gen.generate("cnt-x", _brief(), archetype="nope")


def test_renderer_renders_handbook_1080x1350_dense(tmp_path: Path) -> None:
    spec = _handbook(tmp_path, target_slides=12)
    paths = CarouselRenderer(REPO_ROOT / "fonts").render(spec, tmp_path / "hb")
    assert len(paths) == 12
    assert [p.name for p in paths] == [f"slide-{i}.png" for i in range(1, 13)]
    for path in paths:
        with Image.open(path) as im:
            assert im.size == (1080, 1350)
            # Dense, non-uniform slide (media check ceiling is 0.88 uniform).
            colours = im.convert("RGB").getcolors(maxcolors=1_000_000)
            assert colours is not None and len(colours) > 50
            top_colour_share = max(n for n, _ in colours) / (1080 * 1350)
            assert top_colour_share < 0.88
    cover_bytes = paths[0].read_bytes()
    cta_bytes = paths[-1].read_bytes()
    assert cover_bytes != cta_bytes
    assert len(cta_bytes) > 10_000  # oversized keyword pill + bullets painted


def test_renderer_legacy_and_font_fallback(tmp_path: Path) -> None:
    legacy = _generator(tmp_path).generate("cnt-legacy", _brief())
    paths = CarouselRenderer(REPO_ROOT / "fonts").render(legacy, tmp_path / "legacy")
    assert len(paths) == len(legacy["slides"])
    with Image.open(paths[0]) as im:
        assert im.size == (1080, 1350)

    # No fonts_dir: falls back to repo fonts / system fonts, still renders.
    dense = {
        "keyword": "SPARKOOM",
        "slides": [{
            "slide_type": "preview",
            "title": "A very long section title that must wrap and shrink to fit the card",
            "subtitle": "Preview from the PDF",
            "pdf_page": 4,
            "bullets": ["A dense bullet with plenty of detail about shuffles, skew, "
                        "spill and executor memory that wraps over several lines."] * 6,
            "code": "df.repartition(200, 'user_id')\n" + "x = " + "y" * 120,
            "language": "python",
        }],
    }
    paths = CarouselRenderer().render(dense, tmp_path / "dense")
    assert len(paths) == 1
    with Image.open(paths[0]) as im:
        assert im.size == (1080, 1350)
        assert len(im.convert("RGB").getcolors(maxcolors=1_000_000)) > 50
