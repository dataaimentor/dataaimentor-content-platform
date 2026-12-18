"""Carousel dynamic keyword/PDF + YouTube description keyword line."""
from __future__ import annotations
import importlib.util, json
from pathlib import Path
from content_platform.core.state_manager import StateManager
from content_platform.generators.caption_generator import CaptionGenerator
from content_platform.generators.carousel_generator import CarouselGenerator
from content_platform.lead_magnet.per_reel import create_per_reel_lead_magnet, load_registry

ROOT = Path(__file__).resolve().parents[2]
BRIEF = {
    "topic": "Delta Lake MERGE Upserts", "category": "Data Engineering",
    "difficulty": "intermediate",
    "learning_objective": "Use MERGE for idempotent upserts safely.",
    "technical_explanation": "MERGE matches source rows to target rows atomically.",
    "key_concepts": ["MERGE matching", "Idempotent reruns"],
    "practical_example": {"explanation": "Upsert orders.", "code": "MERGE INTO t USING s ON t.id=s.id", "language": "sql"},
    "common_mistakes": ["Non-deterministic match keys"],
    "official_references": [{"title": "Delta", "url": "https://docs.delta.io"}],
}

def _gen(tmp_path):
    return CarouselGenerator(StateManager(data_dir=tmp_path, schemas_dir=ROOT / "schemas"))

def test_standard_carousel_dynamic_keyword_slide_equals_caption(tmp_path):
    spec = _gen(tmp_path).generate("cnt-1", dict(BRIEF), keyword="MERGEUP")
    assert spec["keyword"] == "MERGEUP"
    assert spec["slides"][-1]["title"] == "Comment MERGEUP"
    assert "MERGEUP" in spec["slides"][-1]["bullets"][0]
    offer = create_per_reel_lead_magnet(spec, dict(BRIEF), content_id="cnt-1",
                                        keyword=spec["keyword"], root=tmp_path)
    assert offer["keyword"] == "MERGEUP" and Path(offer["path"]).exists()
    assert load_registry(tmp_path / "data/lead_magnet/registry.json")[0]["keyword"] == "MERGEUP"
    caption = CaptionGenerator().generate(spec, per_reel=offer)["caption"]
    assert caption.splitlines()[0].startswith("📘 Comment MERGEUP ")

def test_standard_carousel_derives_keyword_when_not_given(tmp_path):
    spec = _gen(tmp_path).generate("cnt-2", dict(BRIEF))
    assert spec["keyword"] and spec["slides"][-1]["keyword"] == spec["keyword"]

def test_youtube_description_keyword_pdf_line(tmp_path):
    spec_ = importlib.util.spec_from_file_location("upload_youtube", ROOT / "scripts/upload_youtube.py")
    mod = importlib.util.module_from_spec(spec_); spec_.loader.exec_module(mod)
    result = tmp_path / "r.json"
    result.write_text(json.dumps({"items": [{"format": "reel", "approved": True,
        "lead_magnet": {"keyword": "MERGEUP", "title": "Delta Lake Guide", "pages": 9,
                        "url": "https://example.test/reel-mergeup.pdf"}}]}))
    desc = mod.description_with_lead_magnet("Follow for more.", result)
    assert desc.splitlines()[0].startswith("📘 Comment MERGEUP")
    assert "https://example.test/reel-mergeup.pdf" in desc
    assert mod.description_with_lead_magnet(desc, result) == desc  # idempotent
    assert mod.description_with_lead_magnet("plain", None) == "plain"
