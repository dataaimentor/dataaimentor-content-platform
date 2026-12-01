"""Regression tests for independent content generation and publishing controls."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_generation_workflows_do_not_depend_on_auto_publish() -> None:
    workflows = (
        ".github/workflows/daily_reels.yml",
        ".github/workflows/daily_carousels.yml",
        ".github/workflows/daily_deep_reels.yml",
        ".github/workflows/content_generation.yml",
        ".github/workflows/daily_research.yml",
    )
    for relative in workflows:
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "if: vars.AUTO_GENERATE != 'false'" in source
        assert "if: vars.AUTO_PUBLISH == 'true'" not in source


def test_manual_generation_commits_the_archive() -> None:
    source = (ROOT / ".github/workflows/content_generation.yml").read_text(encoding="utf-8")
    assert "permissions:\\n  contents: write" in source
    assert "git add -A data/registry/ archive/" in source
    assert "git add -f archive/reels/*/video.mp4" in source


def test_only_publishing_workflow_is_gated_by_auto_publish() -> None:
    source = (ROOT / ".github/workflows/scheduled_publish.yml").read_text(encoding="utf-8")
    assert "vars.AUTO_PUBLISH == 'true'" in source


def test_daily_media_archives_force_add_gitignored_binaries() -> None:
    reels = (ROOT / ".github/workflows/daily_reels.yml").read_text(encoding="utf-8")
    carousels = (ROOT / ".github/workflows/daily_carousels.yml").read_text(encoding="utf-8")
    deep = (ROOT / ".github/workflows/daily_deep_reels.yml").read_text(encoding="utf-8")
    assert "git add -f archive/reels/*/video.mp4" in reels
    assert "git add -f archive/carousels/*/slide_*.png" in carousels
    assert "git add -f archive/guides/*/guide.pdf" in deep
