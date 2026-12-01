"""End-to-end pipeline validation test using mock models and real renderers."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from content_platform.core.pipeline import ContentPipeline
from content_platform.utils.config_loader import load_platform_config


def test_end_to_end_pipeline_all_formats(tmp_path: Path) -> None:
    base_cfg = load_platform_config()
    settings = {
        **base_cfg.settings,
        "storage": {**base_cfg.settings.get("storage", {}), "r2_enabled": False},
        "paths": {
            **base_cfg.settings["paths"],
            "data_dir": str(tmp_path / "data"),
            "output_dir": str(tmp_path / "output"),
            "storage_dir": str(tmp_path / "output" / "storage"),
            "archive_dir": str(tmp_path / "archive"),
        },
    }
    cfg = replace(base_cfg, settings=settings)
    pipeline = ContentPipeline(cfg)

    result = pipeline.run_for_topic(
        topic="Python Generators vs Lists for Streaming ETL",
        category="Python",
        pillar="Data Engineering",
        formats=["reel", "carousel", "guide"],
    )

    assert len(result["items"]) == 3
    for item in result["items"]:
        # The configured QA model is mock-only: generation and archiving proceed,
        # but mock scores are never accepted as publication authorization.
        assert item["approved"] is False
        assert item["qa_blockers"]
        assert Path(item["archive_dir"]).exists()
        assert len(item["media_paths"]) >= 1
        for mpath in item["media_paths"]:
            assert Path(mpath).exists()

    assert cfg.auto_publish is False
    # No mock-reviewed content is allowed into the publishing queue.
    assert pipeline.pub_queue.list_queue() == []
