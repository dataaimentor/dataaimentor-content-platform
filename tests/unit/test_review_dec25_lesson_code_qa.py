"""25 Dec 2026: lesson reels carry code as lists of on-screen fragments; the
deterministic check crashed on them ('list' object has no attribute 'strip')
and the 08:00 Data Trap reel could not be generated."""
from content_platform.quality.deterministic_checks import run_deterministic_checks


def _reel(fmt, code):
    scenes = [{"narration": "One two three.", "headline": "Find the bug", "body": "", "code": code}] * 3
    return {"format": fmt, "scenes": scenes, "topic": "Data Trap #1: BETWEEN on timestamps"}


def test_list_code_fragments_do_not_crash_or_block():
    spec = _reel("guides_lesson", ["WHERE order_ts >= '2026-12-01'", "  AND order_ts <  '2027-01-01';"])
    assert not [b for b in run_deterministic_checks("reel", spec) if "code" in b.lower() or "syntax" in b.lower()]
    spec = _reel("simple_explainer", [">>> round(2.5)"])
    assert not [b for b in run_deterministic_checks("reel", spec) if "syntax" in b.lower()]


def test_empty_list_code_is_flagged():
    assert "Empty code block." in run_deterministic_checks("reel", _reel("guides_lesson", ["", " "]))


def test_other_reels_still_parse_python():
    spec = _reel("reel", ["def f(:", "  pass"])
    assert any("syntax" in b.lower() for b in run_deterministic_checks("reel", spec))
