"""Regression tests for independent generation and per-workflow publishing controls."""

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


def test_manual_generation_commits_the_archive() -> None:
    source = (ROOT / ".github/workflows/content_generation.yml").read_text(encoding="utf-8")
    assert "permissions:\n  contents: write" in source
    assert "git add -A data/registry/ archive/" in source
    assert "git add -f archive/reels/*/video.mp4" in source


def test_daily_workflows_publish_their_own_generated_content() -> None:
    workflows = {
        ".github/workflows/daily_reels.yml": ("--formats reel", "--publish-now", "--topic-offset 0"),
        ".github/workflows/daily_carousels.yml": ("--formats carousel", "--publish-now", "--topic-offset 1"),
        ".github/workflows/daily_deep_reels.yml": ("--formats reel guide", "--publish-now", "--topic-offset 2"),
    }
    for relative, required in workflows.items():
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "vars.AUTO_PUBLISH == 'true'" in source
        assert "github.event_name == 'schedule'" in source
        assert "github.event_name == 'workflow_dispatch' && inputs.live_publish" in source
        assert "github.event_name != 'workflow_dispatch'" not in source
        assert "scripts/publish_scheduled.py" in source
        for token in required:
            assert token in source


def test_standalone_scheduled_publishing_workflow_is_removed() -> None:
    assert not (ROOT / ".github/workflows/scheduled_publish.yml").exists()


def test_archive_validation_never_deletes_historical_assets() -> None:
    workflows = (
        ".github/workflows/daily_reels.yml",
        ".github/workflows/daily_carousels.yml",
        ".github/workflows/daily_deep_reels.yml",
    )
    for relative in workflows:
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "scripts/validate_generated_archives.py pipeline_result.json" in source
        assert "path.unlink()" not in source
    validator = (ROOT / "scripts/validate_generated_archives.py").read_text(encoding="utf-8")
    persistence = (ROOT / "scripts/persist_workflow_state.sh").read_text(encoding="utf-8")
    assert "Historical archive folders were not modified." in validator
    assert "git add -f" in persistence
    assert "archive/" in persistence


def test_pipeline_assigns_the_selected_provider_to_publish_queue_items() -> None:
    pipeline = (ROOT / "src/content_platform/core/pipeline.py").read_text(encoding="utf-8")
    assert 'provider=os.environ.get("PUBLISH_PROVIDER"' in pipeline
    for relative in (
        ".github/workflows/daily_reels.yml",
        ".github/workflows/daily_carousels.yml",
        ".github/workflows/daily_deep_reels.yml",
    ):
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "PUBLISH_PROVIDER: ${{ vars.PUBLISH_PROVIDER || 'meta' }}" in source


def test_each_agent_has_an_independent_open_source_model() -> None:
    import json

    registry = json.loads((ROOT / "config/model_registry.json").read_text(encoding="utf-8"))
    agents = json.loads((ROOT / "config/agent_config.json").read_text(encoding="utf-8"))["agents"]
    aliases = [agents[name]["model_alias"] for name in (
        "research_agent", "content_strategy_agent", "technical_qa_agent", "reliability_agent"
    )]
    assert len(set(aliases)) == 4
    primary_models = [registry["aliases"][alias] for alias in aliases]
    assert len(set(primary_models)) == 4
    for model_key in primary_models:
        model = registry["models"][model_key]
        assert model["provider"] == "ollama"
        assert model["is_paid"] is False
        assert model["license_category"] == "osi_approved"
        assert model["license_name"] in ("Apache-2.0", "MIT")
        assert model["fallback"] in registry["models"]
        fallback = registry["models"][model["fallback"]]
        assert fallback["provider"] == "ollama"
        assert fallback["is_paid"] is False
        assert fallback["license_name"] in ("Apache-2.0", "MIT")


def test_daily_generation_workflows_bootstrap_local_ollama_without_hosted_api_keys() -> None:
    for relative in (
        ".github/workflows/daily_reels.yml",
        ".github/workflows/daily_carousels.yml",
        ".github/workflows/daily_deep_reels.yml",
    ):
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "scripts/setup_ollama_github_runner.sh" in source
        assert "OPENROUTER_API_KEY" not in source
        assert "GROQ_API_KEY" not in source
        assert "GITHUB_TOKEN" not in source

def test_daily_workflows_have_independent_non_cancelling_groups() -> None:
    for relative in (
        ".github/workflows/daily_reels.yml",
        ".github/workflows/daily_carousels.yml",
        ".github/workflows/daily_deep_reels.yml",
    ):
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "group: ${{ github.workflow }}" in source
        assert "cancel-in-progress: false" in source
        assert "platform-global-automation-state" not in source

    for relative in (
        ".github/workflows/content_generation.yml",
        ".github/workflows/daily_research.yml",
    ):
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "group: platform-global-automation-state" in source
        assert "cancel-in-progress: false" in source



def test_manual_daily_runs_default_to_publishing_when_master_switch_is_enabled() -> None:
    workflows = (
        ".github/workflows/daily_reels.yml",
        ".github/workflows/daily_carousels.yml",
        ".github/workflows/daily_deep_reels.yml",
    )
    for relative in workflows:
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert 'live_publish:\n        description: "Allow Instagram publishing for this manual run"\n        type: boolean\n        default: true' in source
        assert "Manual publishing was requested, but repository variable AUTO_PUBLISH is not set to true." in source


def test_publish_cli_returns_failure_when_provider_did_not_publish() -> None:
    import pytest
    from scripts.publish_scheduled import _assert_publish_success

    with pytest.raises(SystemExit) as failed:
        _assert_publish_success({"status": "failed", "error": "Meta rejected media"}, "meta")
    assert failed.value.code == 1

    with pytest.raises(SystemExit) as missing_id:
        _assert_publish_success({"status": "ok"}, "meta")
    assert missing_id.value.code == 1

    _assert_publish_success(
        {"status": "ok", "provider": "meta", "instagram_media_id": "ig-media-123"},
        "meta",
    )
    _assert_publish_success(
        {"status": "ok", "provider": "zapier", "webhook_delivery_status": "delivered"},
        "zapier",
    )


def test_auto_publish_workflows_fail_fast_on_missing_provider_or_r2_configuration() -> None:
    for relative in (
        ".github/workflows/daily_reels.yml",
        ".github/workflows/daily_carousels.yml",
        ".github/workflows/daily_deep_reels.yml",
    ):
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "Validate automatic publishing configuration" in source
        assert "vars.AUTO_PUBLISH == 'true'" in source
        assert "R2_PUBLIC_BASE_URL must be a public HTTPS URL." in source
        assert "META_IG_USER_ID" in source
        assert "META_ACCESS_TOKEN" in source
