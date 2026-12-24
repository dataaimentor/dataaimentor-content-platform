"""Tests for Reel, Carousel, Guide, and Caption generators and renderers."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from content_platform.agents.research_agent import ResearchAgent
from content_platform.core.state_manager import StateManager
from content_platform.generators.caption_generator import CaptionGenerator
from content_platform.generators.carousel_generator import CarouselGenerator
from content_platform.generators.guide_generator import GuideGenerator
from content_platform.generators.reel_generator import ReelGenerator
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.renderers.carousel_renderer import CarouselRenderer
from content_platform.renderers.pdf_renderer import PDFRenderer
from content_platform.renderers.reel_renderer import ReelRenderer
from content_platform.utils.config_loader import load_platform_config


def _sample_brief(tmp_path: Path) -> dict:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    gw = InferenceGateway(ModelRouter(cfg.models))
    agent = ResearchAgent(gw, sm, cfg.agents)
    res = agent.run({"topic": "Python Generators vs Lists for ETL", "category": "Python"})
    assert res.success
    return res.data


def test_generators_and_renderers_produce_valid_media(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    brief = _sample_brief(tmp_path)

    # 1. Carousel
    carousel_spec = CarouselGenerator(sm).generate("cnt-car-1", brief)
    carousel_paths = CarouselRenderer(cfg.root_dir / "fonts").render(
        carousel_spec, tmp_path / "carousel"
    )
    assert 4 <= len(carousel_paths) <= 10
    with Image.open(carousel_paths[0]) as im:
        assert im.size == (1080, 1350)

    # 2. PDF Guide
    guide_spec = GuideGenerator(sm).generate("cnt-guide-1", brief)
    pdf_path = PDFRenderer(cfg.resolve_path("templates_dir") / "guides" / "guide_template.html").render(
        guide_spec, tmp_path / "guide" / "guide.pdf"
    )
    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 5000

    # 3. Reel (1080x1920 MP4 + cover.jpg)
    reel_spec = ReelGenerator(sm).generate("cnt-reel-1", brief)
    reel_assets = ReelRenderer(
        cfg.resolve_path("templates_dir") / "reels" / "reel_template.html",
        fps=24,
    ).render(reel_spec, tmp_path / "reel")
    assert reel_assets["video"].exists()
    assert reel_assets["video"].stat().st_size > 10000
    assert reel_assets["cover"].exists()

    # 4. Caption
    cap = CaptionGenerator().generate(reel_spec, category="Python")
    assert "#dataaimentor" in cap["hashtags"]
    # Hook-first captions (24 Dec 2026): line 1 is the hook, line 3 the PDF ask.
    assert cap["caption"].splitlines()[0] == cap["hook"]
    assert cap["caption"].splitlines()[2].startswith("📘 Comment ")
    assert cap["hook"] in cap["caption"]
    assert "Follow @dataaimentor" in cap["caption"]


def test_deep_reel_exceeds_30s_and_20_page_guide_spec(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    brief = _sample_brief(tmp_path)

    deep_spec = ReelGenerator(sm).generate("cnt-deep-1", brief, deep_mode=True)
    total_dur = sum(s["duration_sec"] for s in deep_spec["scenes"])
    assert total_dur > 30.0
    assert len(deep_spec["scenes"]) >= 7

    guide_spec = GuideGenerator(sm).generate("cnt-g20", brief, target_pages=20)
    assert len(guide_spec["sections"]) >= 18
