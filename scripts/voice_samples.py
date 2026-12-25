"""Three samples of Data Trap #1's voiceover, to pick by ear (25 Dec 2026).

Owner's feedback on the live reel: the voice sounds like him, but the
delivery (speed, rhythm) is unpleasant, and the music and cues sound bad.
So these samples use his natural pace instead of the 1.1x speed-up, plain
narration without inserted fillers, one steady pause between sentences
(about the 0.5 s he leaves when he talks), and modest expressiveness:

  A_indicf5_natural.wav     IndicF5, natural pace
  B_chatterbox_natural.wav  Chatterbox at its own pace (cfg 0.5), natural pace
  C_best_with_soft_pad.wav  whichever of A/B is closest to his pace, with the
                            guides-style soft pad under the whole reel
  kokoro.wav                the backup voice, for reference

Each is measured for pace (syllables per second of speech) and printed next
to his own recordings' pace. Never posts anything.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform import trap_series  # noqa: E402
from content_platform.renderers import voice_clone as vc  # noqa: E402
from content_platform.renderers.kokoro_voice import spoken, synthesize as kokoro  # noqa: E402

OUT = Path("out/voice_samples")
HIS_PACE = 5.8  # syllables per second of speech, measured on his recordings (Dec 24 clips)


def pace(path: Path) -> dict:
    """Syllables per second of speech and words per minute (estimate)."""
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    x = x.mean(1)
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / sr)
    X[(f < 300) | (f > 3000)] = 0
    y = np.fft.irfft(X, len(x))
    hop = int(sr * 0.01); n = len(y) // hop
    env = np.sqrt((y[:n * hop].reshape(n, hop) ** 2).mean(1))
    env = np.convolve(env, np.ones(5) / 5, "same")
    db = 20 * np.log10(env + 1e-9); thr = np.percentile(db, 90) - 18
    voiced = db > thr
    peaks = [i for i in range(2, len(db) - 2) if db[i] > thr and db[i] == db[max(0, i - 8):i + 9].max()
             and db[i] - db[max(0, i - 15):i + 16].min() > 4]
    speech = max(voiced.sum() * 0.01, 1e-9)
    return {"seconds": round(len(x) / sr, 1), "syllables_per_s": round(len(peaks) / speech, 2),
            "wpm": round(len(peaks) / 1.5 / (len(x) / sr) * 60)}


def natural_plan(scenes, tail: str) -> list[dict]:
    lines = []
    for sc in scenes:
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", sc.narration) if s.strip()]
        for j, s in enumerate(sents):
            lines.append({"text": spoken(s), "emotion": None, "pause": 0.5 if j == len(sents) - 1 else 0.35})
    lines.append({"text": spoken(tail), "emotion": None, "pause": 0.3})
    return lines


def run(mode: str, ref: Path, plan_file: Path, text_file: Path, out: Path, extra_env: dict) -> str | None:
    py = vc._python_for(mode)
    if not py:
        return f"{mode} not installed"
    env = {**os.environ, **extra_env}
    try:
        p = subprocess.run([py, str(vc.CLI), "--mode", mode, "--ref", str(ref), "--text-file", str(text_file),
                            "--plan", str(plan_file), "--out", str(out), "--budget", "1500", "--max-wer", "1.0"],
                           capture_output=True, text=True, timeout=1900, env=env)
    except subprocess.TimeoutExpired:
        return f"{mode} timed out"
    print(f"--- {mode} log ---\n" + (p.stdout + p.stderr)[-5000:], flush=True)
    return None if p.returncode == 0 and out.exists() else f"{mode} failed (exit {p.returncode})"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    trap = trap_series.load()[0]
    lesson = trap_series.build_lesson(trap, trap["keyword"])
    tail = f"Follow @dataaimentor. Comment {lesson.keyword} for the free PDF."
    script = " ".join(s.narration for s in lesson.scenes) + " " + tail
    kokoro(script, OUT / "kokoro.wav")
    report = {"his_pace_syllables_per_s": HIS_PACE, "kokoro": pace(OUT / "kokoro.wav")}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        ref = vc.prepare_reference(work)
        if ref is None:
            print("no VOICE_REF_B64 secret: only the Kokoro sample was made")
            return 1
        report["his_reference_clip"] = pace(ref)
        plan = natural_plan(lesson.scenes, tail)
        (work / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        (work / "script.txt").write_text(spoken(script), encoding="utf-8")
        wanted = os.environ.get("SAMPLE_ENGINES", "indicf5,chatterbox")
        a = OUT / "A_indicf5_natural.wav"
        err = run("indicf5", ref, work / "plan.json", work / "script.txt", a, {})
        report["A_indicf5"] = pace(a) if not err else err
        b = OUT / "B_chatterbox_natural.wav"
        if "chatterbox" in wanted:
            err = run("chatterbox", ref, work / "plan.json", work / "script.txt", b, {"VOICE_CFG_WEIGHT": "0.5"})
            report["B_chatterbox"] = pace(b) if not err else err
        else:
            report["B_chatterbox"] = "skipped"
    made = [(p, report[k]) for p, k in ((a, "A_indicf5"), (b, "B_chatterbox")) if isinstance(report[k], dict)]
    if made:
        best, _ = min(made, key=lambda m: abs(m[1]["syllables_per_s"] - HIS_PACE))
        from content_platform.renderers.bgm import mix_under
        from content_platform.utils.ffmpeg_bin import ffmpeg
        mix_under(best, OUT / "C_best_with_soft_pad.wav", key=trap["keyword"], ffmpeg=ffmpeg(), style="pad")
        report["C_uses"] = best.name
    print("VOICE SAMPLE REPORT " + json.dumps(report), flush=True)
    (OUT / "report.json").write_text(json.dumps(report, indent=1))
    return 0 if made else 2


if __name__ == "__main__":
    sys.exit(main())
