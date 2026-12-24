"""Make SQL Trap #1's voiceover in each voice engine, to compare by ear.

Writes out/voice_samples/{chatterbox,openvoice,kokoro}.wav. Needs the
VOICE_REF_B64 secret and VOICE_CLONE_PYTHON (the voice_samples workflow sets
both). Each engine runs on its own, so one failing still leaves the others.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform import trap_series  # noqa: E402
from content_platform.renderers import voice_clone as vc  # noqa: E402
from content_platform.renderers.kokoro_voice import spoken, synthesize as kokoro  # noqa: E402

OUT = Path("out/voice_samples")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    trap = trap_series.load()[0]
    lesson = trap_series.build_lesson(trap, trap["keyword"])
    from content_platform.renderers.humanize import humanize_scenes
    script = humanize_scenes(lesson.scenes) + \
        f" Follow @dataaimentor. Comment {lesson.keyword} for the free PDF."
    kokoro(script, OUT / "kokoro.wav")
    print("kokoro: ok")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        ref = vc.prepare_reference(work)
        if ref is None:
            print("no VOICE_REF_B64 secret: only the Kokoro sample was made")
            return 1
        text = work / "script.txt"
        text.write_text(spoken(script), encoding="utf-8")
        ok_i = vc._run(["--mode", "indicf5", "--ref", str(ref), "--text-file", str(text),
                        "--out", str(OUT / "indicf5.wav"), "--budget", "1500",
                        "--max-wer", "1.0"], 1800, "indicf5")
        if ok_i:
            vc._tempo(OUT / "indicf5.wav")
        print("indicf5:", "ok" if ok_i else "FAILED")
        ok_c = vc._run(["--mode", "chatterbox", "--ref", str(ref), "--text-file", str(text),
                        "--out", str(OUT / "chatterbox.wav"), "--budget", "900"], 1100)
        if ok_c:
            vc._tempo(OUT / "chatterbox.wav")
        print("chatterbox:", "ok" if ok_c else "FAILED")
        ok_o = vc._run(["--mode", "openvoice", "--ref", str(ref), "--base", str(OUT / "kokoro.wav"),
                        "--out", str(OUT / "openvoice.wav")], 900)
        print("openvoice:", "ok" if ok_o else "FAILED")
        try:  # the reel as it will sound: best voice + music bed
            from content_platform.renderers.bgm import mix_under
            from content_platform.utils.ffmpeg_bin import ffmpeg
            best = next(p for p in (OUT / "indicf5.wav", OUT / "chatterbox.wav",
                                    OUT / "kokoro.wav") if p.exists())
            mix_under(best, OUT / "final_with_music.wav", key=trap["keyword"], ffmpeg=ffmpeg())
            print("final_with_music:", best.name)
        except Exception as exc:  # noqa: BLE001
            print("music mix FAILED:", exc)
    return 0 if (ok_i or ok_c or ok_o) else 2


if __name__ == "__main__":
    sys.exit(main())
