"""Render sample reels in guides' look, never posted (25 Dec 2026).

Writes output/samples/<name>/reel.mp4 and cover.jpg for one Data Trap and
one simple explainer. With the Kaggle secrets set, his IndicF5 voice and the
art library are made on Kaggle's free GPU first; Kokoro speaks if that fails.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from content_platform import explainer as E  # noqa: E402
from content_platform import trap_series as T  # noqa: E402
from content_platform.guides_engine.render import qa, render  # noqa: E402
from content_platform.gpu import kaggle  # noqa: E402
from content_platform.renderers.kokoro_voice import synthesize  # noqa: E402

OUT = ROOT / "output" / "samples"
ART_DIR = ROOT / "assets" / "art" / "library"
GPU = {"voice": {}, "art": {}}


def one(name: str, lesson, explainer: bool) -> dict:
    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    script = " ".join(s.narration for s in lesson.scenes)
    his = OUT / "_gpu" / "voice" / f"{name}.wav"
    voice = "indicf5 (Kaggle GPU)" if his.exists() else None
    wav = his
    if not his.exists() and os.environ.get("VOICE_INDICF5_PYTHON"):
        # 25 Dec 2026 (owner): "simply use this indic model inside the github"
        import time as _t
        from content_platform.renderers import voice_clone
        t0 = _t.monotonic()
        used = voice_clone.synthesize(script, d / "voice.wav")
        if used:
            wav, voice = d / "voice.wav", f"{used} (GitHub CPU, {round((_t.monotonic() - t0) / 60)} min)"
    if voice is None:
        voice = "kokoro"
        wav = synthesize(script, d / "voice.wav")
    meta = render(lesson, d / "render", wav, explainer=explainer)
    check = qa(meta, d / "qa")
    shutil.copy(meta["video"], d / "reel.mp4")
    shutil.copy(meta["cover"], d / "cover.jpg")
    for kf in sorted(Path(meta["video"]).parent.glob("keyframes/*.jpg")):
        shutil.copy(kf, d / kf.name)
    shutil.rmtree(d / "render", ignore_errors=True)
    shutil.rmtree(d / "qa", ignore_errors=True)
    (d / "voice.wav").unlink(missing_ok=True)
    report = {"name": name, "voice": voice, "art": meta.get("art"), "design": meta["design"], "scenes": meta["scene_types"],
              "duration": meta["duration_seconds"], "qa_blockers": check["blockers"]}
    print("SAMPLE", json.dumps(report))
    return report


def gpu(lessons: dict) -> dict:
    """His voice for each sample and the missing art library images, on Kaggle."""
    if not kaggle.ready():
        return {"skipped": "no KAGGLE_USERNAME / KAGGLE_KEY"}
    art = json.loads((ROOT / "config" / "art_library.json").read_text())
    todo = [i for i in art["items"] if not (ART_DIR / f"{i['name']}.jpg").exists()]
    scripts = {n: " ".join(s.narration for s in l.scenes) for n, l in lessons.items()} if os.environ.get("KAGGLE_VOICE", "on") != "off" else None
    job = kaggle.build_job(scripts, {**art, "items": todo} if todo else None, OUT / "_work")
    result = kaggle.run(job, OUT / "_gpu", OUT / "_work")
    ART_DIR.mkdir(parents=True, exist_ok=True)
    for img in (OUT / "_gpu" / "art").glob("*.jpg"):
        shutil.move(str(img), ART_DIR / img.name)
    print("KAGGLE", json.dumps({k: v for k, v in result.items() if k != "log_tail"})[:3000], flush=True)
    if result.get("log_tail"):
        print("KAGGLE LOG", result["log_tail"], flush=True)
    return result


def main() -> int:
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    trap = T.by_title("Data Trap #2: round(2.5) is 2") or T.load()[0]
    ex = E.load()[0]
    lessons = {"data-trap": T.build_lesson(trap, trap.get("keyword", "TRAP")), "explainer": E.build(ex)}
    if only:
        lessons = {only: lessons[only]}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "_work").mkdir(exist_ok=True)
    g = {}
    if os.environ.get("KAGGLE_VOICE", "off") == "on" or os.environ.get("KAGGLE_ART", "off") == "on":
        try:
            g = gpu(lessons)
        except Exception as exc:  # noqa: BLE001 - samples still render
            g = {"error": str(exc)[:500]}
            print("KAGGLE failed:", exc, flush=True)
    reports = [one(n, l, n == "explainer") for n, l in lessons.items()]
    (OUT / f"report-{only or 'all'}.json").write_text(json.dumps({"gpu": {k: v for k, v in g.items() if k != "log_tail"},
                                                 "samples": reports}, indent=2))
    shutil.rmtree(OUT / "_gpu", ignore_errors=True)
    shutil.rmtree(OUT / "_work", ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
