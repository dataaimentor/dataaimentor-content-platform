"""Live-ready quality: presenter hero, receipt cards, real data, narration."""
import pathlib

from content_platform.generators.reel_generator import _receipt, _speak_duration
from content_platform.lead_magnet.per_reel import build_pdf, pdf_page_count
from content_platform.renderers.remotion_renderer import build_props

ROOT = pathlib.Path(__file__).resolve().parents[2]
REEL = (ROOT / "remotion/src/Reel.tsx").read_text()

BRIEF = {
    "topic": "DuckDB Window Functions",
    "learning_objective": "Rank rows without a warehouse.",
    "practical_example": {"code": "SELECT rank() OVER () FROM t",
                          "expected_output": "3 rows in 0.02s",
                          "explanation": "Runs locally."},
    "official_references": [{"title": "DuckDB docs",
                             "url": "https://duckdb.org/docs/stable/"}],
    "common_mistakes": ["Ranking in Python loops"],
}


def test_receipt_only_from_real_proof():
    r = _receipt(BRIEF, {}, BRIEF["topic"])
    assert r == {"name": "DuckDB Window Functions", "domain": "duckdb.org",
                 "stat": "3 rows in 0.02s",
                 "benefit": "Rank rows without a warehouse."}
    no_proof = {**BRIEF, "practical_example": {}, "official_references": []}
    assert _receipt(no_proof, {}, "X") is None  # never invented


def test_no_simulated_content_left():
    gen = (ROOT / "src/content_platform/generators/reel_generator.py").read_text()
    assert "guessed" not in gen and "verified in prod" not in gen
    assert "guessed" not in REEL  # fake table fallback removed


def test_presenter_and_receipt_components():
    assert "const Presenter" in REEL and "const ReceiptCard" in REEL
    assert "<Presenter size={scene.receipt ? 300 : 560}" in REEL          # cinematic hero
    assert "scene.receipt ? <ReceiptCard" in REEL  # dual text layer
    assert "Comment {keyword}" in REEL             # outro keyword reminder


def test_props_carry_receipt():
    spec = {"topic": "T", "scenes": [{"scene_type": "mechanism",
            "receipt": {"name": "N", "domain": "d.io", "stat": "S",
                        "benefit": "B"}}]}
    props = build_props(spec, [4.0])
    assert props["scenes"][0]["receipt"]["domain"] == "d.io"


def test_speak_duration_follows_voice():
    assert _speak_duration("one two three", 4.6) == 4.6
    assert _speak_duration(" ".join(["word"] * 26), 4.6) > 9


def test_pdf_polish_bold_and_rule():
    pdf = build_pdf("Guide", "DUCKDB", [("Concept", ["Line one."])])
    assert b"Helvetica-Bold" in pdf and pdf_page_count(pdf) == 3
