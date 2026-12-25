"""Owner's audio rules (25 Dec 2026): expressive lines, varied pauses,
flat-voice rejection, CC0/self-made sound library and cue placement."""
import json
from pathlib import Path
import math
import shutil
import wave
from types import SimpleNamespace as NS

import numpy as np
import pytest

from content_platform.renderers import expressive, prosody, sfx_library


def _scenes():
    return [NS(type="hook", narration="Your query returned 10 rows, but the real total is 12?"),
            NS(type="setup", narration="Here is the table we start with."),
            NS(type="stat", narration="It returned 10 instead of 12."),
            NS(type="code", narration="Use COUNT star to keep the NULL rows."),
            NS(type="points", narration="Never count a nullable column by mistake.")]


def test_every_line_gets_a_mood_and_uneven_pauses():
    plan = expressive.plan_from_scenes(_scenes(), tail="Comment TRAP for the PDF.")
    assert [p["emotion"] for p in plan][:4] == ["curious", "calm", "surprised", "calm"]
    assert plan[2]["text"].startswith("Hmm...") and plan[3]["text"].startswith("See?")
    assert plan[4]["emotion"] == "serious" and plan[-1]["emotion"] == "excited"
    pauses = [p["pause"] for p in plan]
    assert len(set(pauses)) >= 4 and all(0.12 <= x <= 0.9 for x in pauses)
    assert plan[1]["pause"] > expressive.BASE_PAUSE["calm"]  # beat before the reveal


def test_script_agent_emotion_wins():
    sc = _scenes(); sc[1].emotion = "excited"
    assert expressive.plan_from_scenes(sc)[1]["emotion"] == "excited"
    sc[1].emotion = "angry"  # unknown -> tagged
    assert expressive.plan_from_scenes(sc)[1]["emotion"] in expressive.EMOTIONS


def _wav(path, f0_fn, secs=3.0, sr=16000):
    t = np.arange(int(secs * sr)) / sr
    ph = 2 * np.pi * np.cumsum(f0_fn(t)) / sr
    x = sum(np.sin(k * ph) / k for k in range(1, 6)) * 0.3
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg needed")
def test_flat_voice_is_caught_and_lively_voice_passes(tmp_path):
    flat, lively = tmp_path / "flat.wav", tmp_path / "lively.wav"
    _wav(flat, lambda t: np.full(t.size, 140.0))
    _wav(lively, lambda t: 150 * 2 ** (3 * np.sin(2 * np.pi * 0.7 * t) / 12))
    assert prosody.is_monotone(flat)
    assert not prosody.is_monotone(lively)
    assert prosody.pitch_spread(lively) > 1.5


def test_library_is_only_cc0_or_self_made(tmp_path, monkeypatch):
    lib = sfx_library.library()
    assert {"faaah", "bruh", "boom", "sad_trombone", "whoosh", "pop"} <= set(lib)
    assert all(e["licence"].lower() in sfx_library.ALLOWED_LICENCES for e in lib.values())
    (tmp_path / "library.json").write_text(json.dumps({
        "ripped": {"file": "x.mp3", "licence": "unknown", "tags": ["reaction"]},
        "freebie": {"file": "y.mp3", "licence": "CC0", "tags": ["reaction"]}}))
    monkeypatch.setattr(sfx_library, "ASSETS", tmp_path)
    lib = sfx_library.library()
    assert "freebie" in lib and "ripped" not in lib
    assert "faaah" in sfx_library.by_tag("punchline")


def test_synth_sounds_are_real_audio(tmp_path):
    out = sfx_library.materialise(["faaah", "boom", "correct"], tmp_path)
    for n in ("faaah", "boom", "correct"):
        with wave.open(str(out / f"{n}.wav")) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2")
            assert w.getnframes() > 4000 and np.abs(x).max() > 10000


def test_cues_follow_the_plan():
    plan = expressive.plan_from_scenes(_scenes(), tail="Comment TRAP.")[:5]
    cues = sfx_library.cues_for(plan, [4.0] * 5, lead=1.0, reaction="boom")
    names = [c.name for c in cues]
    assert names.count("whoosh") == 4 and names.count("boom") == 1 and "correct" in names
    boom = next(c for c in cues if c.name == "boom")
    assert math.isclose(boom.time_sec, 1.0 + 8.0 + 0.05)
    assert all(c.gain_db <= -16 for c in cues)  # voice always leads


def test_worker_reads_moods_and_pauses():
    from content_platform.renderers import voice_clone_cli as cli
    plan = [{"text": "Wait, what? It broke.", "emotion": "surprised", "pause": 0.5},
            {"text": "Use COUNT star.", "emotion": "calm", "pause": 0.2}]
    lines = cli._lines("", plan, 260)
    assert lines == [("Wait, what?", "surprised", 0.12), ("It broke.", "surprised", 0.5),
                     ("Use COUNT star.", "calm", 0.2)]
    assert cli.EXAGGERATION == expressive.EXAGGERATION
    assert cli._lines("One. Two.", None, 260) == [("One.", None, 0.08), ("Two.", None, 0.08)]


def test_clone_gets_the_plan_and_mood_clips_and_skips_flat_voice(tmp_path, monkeypatch):
    import base64
    from content_platform.renderers import voice_clone as vc
    monkeypatch.setattr(vc, "prepare_reference",
                        lambda work, env="VOICE_REF_B64", name="ref_clean.wav":
                        (work / name).write_bytes(b"x") or (work / name)
                        if env in ("VOICE_REF_B64", "VOICE_REF_CALM_B64") else None)
    monkeypatch.setattr(vc, "_python_for", lambda mode: "/usr/bin/python3")
    monkeypatch.setattr(vc, "clone_python", lambda: "/usr/bin/python3")
    monkeypatch.setattr(vc, "_tempo", lambda p: None)
    calls = []

    def fake_run(args, timeout, mode="chatterbox"):
        calls.append((mode, args))
        out = Path(args[args.index("--out") + 1]); out.write_bytes(b"\0" * 20000)
        return True
    monkeypatch.setattr(vc, "_run", fake_run)
    flat = {"n": 0}

    def fake_flat(p):
        flat["n"] += 1
        return flat["n"] == 1          # IndicF5 comes out flat, Chatterbox doesn't
    monkeypatch.setattr(vc, "_flat", fake_flat)
    monkeypatch.setenv("VOICE_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("VOICE_ENGINES", "indicf5,chatterbox")
    plan = expressive.plan_from_scenes(_scenes())
    used = vc.synthesize("x", tmp_path / "v.wav", plan=plan)
    assert used == "chatterbox" and [c[0] for c in calls] == ["indicf5", "chatterbox"]
    args = calls[0][1]
    assert "--plan" in args and "--ref-dir" in args
    saved = json.loads(Path(args[args.index("--plan") + 1]).read_text()) if Path(args[args.index("--plan") + 1]).exists() else None
    assert saved is None or saved[0]["emotion"] == "curious"


def test_live_music_and_cues_are_off_until_he_picks(monkeypatch):
    import inspect
    from content_platform.core import pipeline
    src = inspect.getsource(pipeline)
    assert 'os.environ.get("BGM", "off")' in src and 'os.environ.get("SFX", "off")' in src


def test_soft_pad_is_continuous_and_smooth():
    from content_platform.renderers import bgm
    x = bgm.pad(20.0, "SQLTRAP1")
    assert x.size == int(20 * bgm.SR) and float(np.abs(x).max()) <= 0.61
    mid = x[int(2 * bgm.SR):int(18 * bgm.SR)]
    win = int(0.25 * bgm.SR)
    rms = [float(np.sqrt(np.mean(mid[i:i + win] ** 2))) for i in range(0, mid.size - win, win)]
    assert min(rms) > 0.25 * max(rms)          # never drops out between chords
    assert float(np.abs(np.diff(mid)).max()) < 0.05   # no clicks at chord changes
