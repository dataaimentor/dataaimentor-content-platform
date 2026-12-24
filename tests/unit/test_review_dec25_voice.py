"""25 Dec 2026: Kokoro voice backend and no silent-tone reels."""
from pathlib import Path

import pytest

from content_platform.renderers.kokoro_voice import spoken
from content_platform.renderers.reel_renderer import ReelRenderer

TEMPLATE = Path(__file__).resolve().parents[2] / "templates/reels/reel_template.html"


def test_spoken_reads_tech_words_out_loud():
    assert spoken("Follow @dataaimentor for ETL and LLM tips") == \
        "Follow Data A I Mentor for E T L and L L M tips"


def test_required_voice_refuses_tone(monkeypatch, tmp_path):
    monkeypatch.setenv("TTS_REQUIRE_VOICE", "1")
    r = ReelRenderer(TEMPLATE, tts_backend="edge")
    r.tts_retry_delays = ()
    monkeypatch.setattr("content_platform.renderers.reel_renderer.edge_tts.Communicate",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("1006")))
    with pytest.raises(RuntimeError, match="tone fallback refused"):
        r._synthesize_audio("hello", tmp_path / "v.mp3", 3.0)


def test_tone_fallback_kept_when_not_required(monkeypatch, tmp_path):
    monkeypatch.delenv("TTS_REQUIRE_VOICE", raising=False)
    r = ReelRenderer(TEMPLATE, tts_backend="edge")
    r.tts_retry_delays = ()
    monkeypatch.setattr("content_platform.renderers.reel_renderer.edge_tts.Communicate",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("1006")))
    out = r._synthesize_audio("hello", tmp_path / "v.mp3", 1.0)
    assert out.exists()
