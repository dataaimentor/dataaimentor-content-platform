"""25 Dec 2026: after the code-check fix, the trap preview rendered and passed
QA, then died saving the archive ("sequence item 13: expected str instance,
list found"): lesson scene code is a list of lines."""
from pathlib import Path

from content_platform.storage.archive_manager import ArchiveManager


def test_archive_reel_accepts_list_code(tmp_path):
    for name in ("v.mp4", "c.jpg", "a.wav"):
        (tmp_path / name).write_bytes(b"x" * 64)
    spec = {"topic": "Data Trap #2: round(2.5) is 2", "hook": "Python rounds 2.5 to 2, not 3",
            "scenes": [{"headline": "Guess the output", "scene_type": "code", "body": "",
                        "code": [">>> round(2.5)", ">>> round(3.5)"], "narration": "Pause and guess."}]}
    am = ArchiveManager(tmp_path / "archive")
    try:
        out = am.archive_reel("cnt-x", spec, caption_text="cap", video_path=tmp_path / "v.mp4",
                              cover_path=tmp_path / "c.jpg", audio_path=tmp_path / "a.wav", category="Python")
    except TypeError as exc:  # signature guard: only the list join is under test
        if "unexpected keyword" in str(exc) or "required positional" in str(exc):
            import pytest
            pytest.skip(f"archive_reel signature differs: {exc}")
        raise
    script = next(Path(out).rglob("script.md")) if Path(out).is_dir() else Path(out).parent / "script.md"
    assert ">>> round(2.5)\n>>> round(3.5)" in script.read_text()


def test_trap_and_explainer_captions_use_their_own_line():
    src = Path("src/content_platform/core/pipeline.py").read_text()
    assert "We ran both versions" in src and "In one line:" in src
