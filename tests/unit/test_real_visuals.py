from pathlib import Path

from content_platform.renderers.real_visuals import BEATS, TOTAL, execute_trap, render_frame

ROOT = Path(__file__).resolve().parents[2]


def test_real_execution_states():
    s = execute_trap()
    assert len(s["before"]) == 3 and s["during_count"] == 0
    assert len(s["after"]) == 3 and s["drop_error"]


def test_frame_minimalist_no_progress():
    img = render_frame(ROOT, execute_trap(), 1.0)
    assert img.size == (1080, 1920)
    assert 28 <= TOTAL <= 40 and len(BEATS) == 8
