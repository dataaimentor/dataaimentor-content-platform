"""Owner, 27 Dec 2026: the DMed PDF is a free guide of at most 5 pages that
points to the full guide on Gumroad; trap reels reuse the live trap books."""
import tempfile
from pathlib import Path

from content_platform import trap_series
from content_platform.lead_magnet import books, pdf_studio, per_reel
from content_platform.lead_magnet.premium_pdf import brand_problems


def test_trap_reel_gets_a_free_guide_with_its_live_book_and_bundle():
    t = trap_series.load()[0]
    root = Path(tempfile.mkdtemp())
    offer = per_reel.create_per_reel_lead_magnet({"topic": t["title"], "category": "SQL"}, {}, content_id="t1", root=root)
    data = Path(offer["path"]).read_bytes()
    assert 3 <= offer["pages"] <= 5
    assert brand_problems(data) == []
    assert b"FREEGUIDE" in data and pdf_studio.read_design(data)
    book, bundle = books.offer_for(t["title"])
    assert book["status"] == "live" and book["url"].encode() in data
    assert bundle and bundle["url"].encode() in data


def test_topic_without_a_live_book_points_to_the_shop():
    book, bundle = books.offer_for("Some brand new topic nobody wrote yet")
    root = Path(tempfile.mkdtemp())
    offer = per_reel.create_per_reel_lead_magnet({"topic": "Some brand new topic nobody wrote yet"}, {}, content_id="t2", root=root)
    data = Path(offer["path"]).read_bytes()
    assert offer["pages"] <= 5
    assert b"dataaimentor.gumroad.com" in data


def test_every_live_book_link_is_a_gumroad_product():
    data = books.load()
    for slug, b in data["books"].items():
        if b.get("gumroad_url"):
            assert books.live_url(b), slug
    for b in data.get("bundles", {}).values():
        assert books.live_url({"gumroad_url": b["url"]})
