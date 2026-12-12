"""edge-tts is retried before the reel falls back to the silent tone."""

from __future__ import annotations

from pathlib import Path

from content_platform.renderers import reel_renderer
from content_platform.renderers.reel_renderer import ReelRenderer


class _FlakyCommunicate:
    calls = 0

    def __init__(self, text: str, voice: str, rate: str) -> None:
        self.text = text

    async def save(self, path: str) -> None:
        type(self).calls += 1
        if type(self).calls < 3:
            raise RuntimeError("The service closed the connection (close code 1006)")
        Path(path).write_bytes(b"\x00" * 2048)


def test_edge_tts_retries_then_succeeds(monkeypatch, tmp_path: Path) -> None:
    _FlakyCommunicate.calls = 0
    monkeypatch.setattr(reel_renderer.edge_tts, "Communicate", _FlakyCommunicate)
    monkeypatch.setattr(reel_renderer.time, "sleep", lambda _s: None)
    renderer = ReelRenderer.__new__(ReelRenderer)
    renderer.tts_backend = "edge"
    renderer.tts_voice = "en-US-AndrewNeural"
    renderer.tts_rate = "+0%"
    renderer.tts_retry_delays = (5.0, 15.0, 30.0)
    out = renderer._synthesize_audio("hello world", tmp_path / "voiceover.mp3", 3.0)
    assert out.suffix == ".mp3"
    assert _FlakyCommunicate.calls == 3
