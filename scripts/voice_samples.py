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
    script = " ".join(s.narration for s in lesson.scenes) + \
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
        ok_c = vc._run(["--mode", "chatterbox", "--ref", str(ref), "--text-file", str(text),
                        "--out", str(OUT / "chatterbox.wav"), "--budget", "900"], 1100)
        print("chatterbox:", "ok" if ok_c else "FAILED")
        ok_o = vc._run(["--mode", "openvoice", "--ref", str(ref), "--base", str(OUT / "kokoro.wav"),
                        "--out", str(OUT / "openvoice.wav")], 900)
        print("openvoice:", "ok" if ok_o else "FAILED")
    return 0 if (ok_c or ok_o) else 2


if __name__ == "__main__":
    sys.exit(main())
