"""Voice v2 (25 Dec 2026): human touches, our own music bed, IndicF5 English
check, faster delivery."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import numpy as np

from content_platform import trap_series as ts
from content_platform.renderers import bgm, voice_clone as vc
from content_platform.renderers.humanize import humanize, humanize_scenes
from content_platform.utils.ffmpeg_bin import ffmpeg


def test_humanize_adds_at_most_three_touches_in_fixed_places():
    trap = ts.load()[0]
    text = humanize_scenes(ts.build_lesson(trap, trap["keyword"]).scenes)
    assert text.count("Okay so,") == 1 and text.count("Hmm...") == 1 and text.count("See?") == 1
    assert text.index("Okay so,") < text.index("Hmm...") < text.index("See?")
    assert humanize("One. Two.") == "One. Two."


def test_music_bed_is_ours_and_varies():
    a, b = bgm.bed(6, "SQLTRAP1"), bgm.bed(6, "SQLTRAP2")
    assert a.shape == b.shape and np.abs(a).max() <= 0.61
    assert not np.allclose(a, b)


def test_music_sits_under_the_voice(tmp_path):
    voice = tmp_path / "v.wav"
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i",
                    "aevalsrc=0.3*sin(2*PI*200*t)*(0.5+0.5*sin(2*PI*3*t)):s=44100:d=4", str(voice)],
                   check=True)
    out = bgm.mix_under(voice, tmp_path / "m.wav", key="k", ffmpeg=ffmpeg())
    assert out.exists() and out.stat().st_size > voice.stat().st_size * 0.5


def test_word_error_rate():
    spec = importlib.util.spec_from_file_location("cli", vc.CLI)
    cli = importlib.util.module_from_spec(spec); spec.loader.exec_module(cli)
    assert cli._wer("use a half open range", "use a half open range") == 0
    assert cli._wer("use a half open range", "use half range") == 0.4


def test_tempo_makes_it_shorter(tmp_path, monkeypatch):
    w = tmp_path / "t.wav"
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=4", str(w)], check=True)
    before = w.stat().st_size
    monkeypatch.setenv("VOICE_TEMPO", "1.25")
    vc._tempo(w)
    assert w.stat().st_size < before * 0.85
