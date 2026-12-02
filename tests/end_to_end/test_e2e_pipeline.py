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
        assert item["approved"] is True
        assert item["queue_status"] == ("approved" if item["format"] in ("reel", "carousel") else "not_applicable")
        assert len(item["media_paths"]) >= 1
        for mpath in item["media_paths"]:
            assert Path(mpath).exists()

    # Verify auto-publishing is enabled and only QA-approved items enter the queue.
    assert cfg.auto_publish is True
    queued = pipeline.pub_queue.list_queue(approval_status="approved")
    assert len(queued) == 2
    assert all(item["format"] in ("reel", "carousel") for item in queued)
