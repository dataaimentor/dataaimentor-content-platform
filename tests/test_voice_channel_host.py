"""Voice host + private channel host audit regressions (free/local only)."""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.office import voice
from content_platform.office.meet_host import healthcheck
from content_platform.channel_web.server import ChannelWeb


def test_tts_engine_honest_without_engines(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no models/kokoro here
    monkeypatch.delenv("KOKORO_MODEL", raising=False)
    monkeypatch.delenv("KOKORO_VOICES", raising=False)
    monkeypatch.setattr(voice.shutil, "which", lambda _: None)
    assert voice.tts_engine() == "none-labelled-silent"
    out = voice.synthesize("hook_agent", "hello standup", tmp_path / "a.wav")
    assert out["engine"] == "none-labelled-silent"
    assert "placeholder" in out["label"] and Path(out["wav"]).exists()


def test_kokoro_dir_without_weights_not_selected(monkeypatch, tmp_path):
    # Regression: bare models/kokoro dir used to select missing `kokoro` CLI.
    (tmp_path / "models" / "kokoro").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(voice.shutil, "which", lambda _: None)
    assert voice.kokoro_paths() is None
    assert voice.tts_engine() == "none-labelled-silent"


def test_healthcheck_missing_list_consistent():
    h = healthcheck()
    assert h["live_voice_ready"] == (not h["missing_for_live_voice"])
    assert h["meet_link"].endswith("hsx-pwio-jyo")


def test_channel_health_503_until_oauth_configured(monkeypatch):
    for k in ("GITHUB_OAUTH_CLIENT_ID", "GITHUB_OAUTH_CLIENT_SECRET",
              "CHANNEL_SESSION_SECRET", "CEO_CHANNEL_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    code, payload = ChannelWeb(token="").health()
    assert code == 503 and payload["ok"] is False
    assert "GITHUB_OAUTH_CLIENT_ID" in payload["missing"]


def test_channel_health_ok_with_oauth(monkeypatch):
    monkeypatch.setenv("GITHUB_OAUTH_CLIENT_ID", "x")
    monkeypatch.setenv("GITHUB_OAUTH_CLIENT_SECRET", "y")
    monkeypatch.setenv("CHANNEL_SESSION_SECRET", "z")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    code, payload = ChannelWeb(token="").health()
    assert code == 200 and payload["oauth_configured"] is True
    assert payload["allowed_users"] == ["dataaimentor"]
