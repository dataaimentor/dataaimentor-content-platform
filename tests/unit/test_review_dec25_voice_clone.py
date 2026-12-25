"""Cloned voice chain (25 Dec 2026): Chatterbox -> OpenVoice -> Kokoro, with
the reference clip only ever coming from a secret, never the repo."""
from __future__ import annotations

import base64
import os
import stat
import subprocess
from pathlib import Path

import pytest

from content_platform.renderers import voice_clone as vc


def _ffmpeg():
    return vc._ffmpeg()


@pytest.fixture(autouse=True)
def _own_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("VOICE_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("VOICE_TEMPO", "1.0")
    monkeypatch.delenv("VOICE_INDICF5_PYTHON", raising=False)


@pytest.fixture()
def ref_b64(tmp_path):
    clip = tmp_path / "v.opus"
    # speech-like: gliding pitch with syllable-rate loudness changes
    expr = "0.03*sin(2*PI*(180+90*sin(2*PI*1.5*t))*t)*(0.55+0.45*sin(2*PI*4*t))"
    subprocess.run([_ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"aevalsrc={expr}:s=48000:d=5", "-ac", "1",
                    "-c:a", "libopus", "-b:a", "14k", str(clip)], check=True)
    return base64.b64encode(clip.read_bytes()).decode()


def _fake_python(tmp_path, fail_modes=()):
    """A stand-in for the clone venv's python: writes a tone to --out."""
    script = tmp_path / "fakepy"
    script.write_text(f"""#!/bin/sh
mode=""; out=""
while [ $# -gt 0 ]; do
  case "$1" in --mode) mode="$2"; shift;; --out) out="$2"; shift;; esac; shift
done
for f in {' '.join(fail_modes)}; do [ "$mode" = "$f" ] && exit 3; done
"{_ffmpeg()}" -v error -y -f lavfi -i sine=frequency=330:duration=2 -ac 1 -ar 24000 "$out"
echo "$mode" > "$out.mode"
""")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script)


def test_reference_is_cleaned_and_loud(monkeypatch, tmp_path, ref_b64):
    monkeypatch.setenv("VOICE_REF_B64", ref_b64)
    ref = vc.prepare_reference(tmp_path)
    assert ref is not None and ref.exists()
    vol = subprocess.run([_ffmpeg(), "-hide_banner", "-i", str(ref), "-af", "volumedetect",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    mean = float(vol.split("mean_volume:")[1].split("dB")[0])
    assert mean > -30                      # quiet clip boosted (was about -32 dB)
    assert not (tmp_path / "ref_raw.bin").exists()   # decoded secret not left on disk


def test_bad_secret_means_kokoro(monkeypatch, tmp_path):
    monkeypatch.setenv("VOICE_REF_B64", "not base64 at all!!")
    assert vc.prepare_reference(tmp_path) is None


def test_no_clone_env_means_kokoro(monkeypatch, tmp_path, ref_b64):
    monkeypatch.delenv("VOICE_CLONE_PYTHON", raising=False)
    monkeypatch.setenv("VOICE_REF_B64", ref_b64)
    assert vc.synthesize("Hello there.", tmp_path / "o.wav") is None


def test_chatterbox_first(monkeypatch, tmp_path, ref_b64):
    monkeypatch.setenv("VOICE_ENGINES", "indicf5,chatterbox,openvoice")  # opt-in since 25 Dec
    # the fake engines write a pure tone, which the flat-voice check would
    # rightly reject; these tests are about engine order only
    monkeypatch.setenv("VOICE_MIN_PITCH_SEMITONES", "0")
    monkeypatch.setenv("VOICE_REF_B64", ref_b64)
    monkeypatch.setenv("VOICE_CLONE_PYTHON", _fake_python(tmp_path))
    out = tmp_path / "o.wav"
    assert vc.synthesize("This query loses a day of sales.", out) == "chatterbox"
    assert out.stat().st_size > 10_000


def test_openvoice_when_chatterbox_fails(monkeypatch, tmp_path, ref_b64):
    monkeypatch.setenv("VOICE_ENGINES", "indicf5,chatterbox,openvoice")  # opt-in since 25 Dec
    # the fake engines write a pure tone, which the flat-voice check would
    # rightly reject; these tests are about engine order only
    monkeypatch.setenv("VOICE_MIN_PITCH_SEMITONES", "0")
    monkeypatch.setenv("VOICE_REF_B64", ref_b64)
    monkeypatch.setenv("VOICE_CLONE_PYTHON", _fake_python(tmp_path, ("chatterbox",)))
    made = []

    def kokoro(text, path):
        made.append(text)
        subprocess.run([_ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=duration=2", str(path)], check=True)

    out = tmp_path / "o.wav"
    assert vc.synthesize("Spot the bug.", out, kokoro=kokoro) == "openvoice"
    assert made == ["Spot the bug."]


def test_both_fail_returns_none(monkeypatch, tmp_path, ref_b64):
    monkeypatch.setenv("VOICE_REF_B64", ref_b64)
    monkeypatch.setenv("VOICE_CLONE_PYTHON", _fake_python(tmp_path, ("chatterbox", "openvoice")))
    assert vc.synthesize("x.", tmp_path / "o.wav", kokoro=lambda t, p: Path(p).write_bytes(b"0")) is None


def test_secret_maker_fits_github_limit(tmp_path):
    import importlib.util
    src = tmp_path / "note.wav"
    subprocess.run([_ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i",
                    "anoisesrc=d=30:a=0.05", "-ar", "48000", str(src)], check=True)
    spec = importlib.util.spec_from_file_location(
        "mvs", Path(__file__).resolve().parents[2] / "scripts" / "make_voice_secret.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    assert len(mod.make(src)) < 48_000


def test_clip_never_in_repo():
    root = Path(__file__).resolve().parents[2]
    tracked = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True).stdout
    assert "VOICE_REF_B64" not in tracked and "voice-reference" not in tracked


def test_cli_splits_long_text():
    import importlib.util
    spec = importlib.util.spec_from_file_location("cli", vc.CLI)
    cli = importlib.util.module_from_spec(spec); spec.loader.exec_module(cli)
    parts = cli._sentences("One. " + "word, " * 80 + "end. Two!")
    assert parts[0] == "One." and parts[-1] == "Two!" and all(len(p) <= 262 for p in parts)


def test_default_chain_is_indicf5_then_kokoro(monkeypatch, tmp_path):
    """Owner, 25 Dec 2026: "Only indus is good. Then kokoro." """
    from content_platform.renderers import voice_clone as vc
    monkeypatch.delenv("VOICE_ENGINES", raising=False)
    monkeypatch.setattr(vc, "prepare_reference", lambda work, *a, **k: (work / "r.wav").write_bytes(b"x") or (work / "r.wav"))
    monkeypatch.setattr(vc, "_python_for", lambda mode: "/usr/bin/python3")
    monkeypatch.setattr(vc, "clone_python", lambda: "/usr/bin/python3")
    monkeypatch.setenv("VOICE_CACHE_DIR", str(tmp_path / "c"))
    modes = []
    monkeypatch.setattr(vc, "_run", lambda args, timeout, mode="chatterbox": modes.append(args[1]) or False)
    assert vc.synthesize("x", tmp_path / "v.wav", kokoro=lambda t, p: None) is None   # caller uses Kokoro
    assert modes == ["indicf5"]
