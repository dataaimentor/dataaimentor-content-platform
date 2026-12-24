"""QA blocks instead of warning (25 Dec 2026): rendered-frame defects, visual
defects and mock-model scripts stop a reel even on the last attempt."""
from pathlib import Path

SRC = (Path(__file__).resolve().parents[2] / "src/content_platform/core/pipeline.py").read_text()


def test_strict_qa_switch_and_categories():
    assert 'os.environ.get("QA_STRICT", "on")' in SRC
    for marker in ('"frame QA:', '"visual QA:', '"mock model content'):
        assert marker in SRC
    # strict blockers are never downgraded to warnings on the final attempt
    assert 'b.startswith(("frame QA:", "visual QA:",' in SRC


def test_trap_reels_exempt_from_mock_check():
    assert 'not spec.get("trap_series")' in SRC
