"""Render sample reels in guides' look, never posted (25 Dec 2026).

Writes output/samples/<name>/reel.mp4 and cover.jpg for one Data Trap and
one simple explainer, voiced by Kokoro so the run stays short.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from content_platform import explainer as E  # noqa: E402
from content_platform import trap_series as T  # noqa: E402
from content_platform.guides_engine.render import qa, render  # noqa: E402
from content_platform.renderers.kokoro_voice import synthesize  # noqa: E402

OUT = ROOT / "output" / "samples"


def one(name: str, lesson, explainer: bool) -> dict:
    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    wav = synthesize(" ".join(s.narration for s in lesson.scenes), d / "voice.wav")
    meta = render(lesson, d / "render", wav, explainer=explainer)
    check = qa(meta, d / "qa")
    shutil.copy(meta["video"], d / "reel.mp4")
    shutil.copy(meta["cover"], d / "cover.jpg")
    for kf in sorted(Path(meta["video"]).parent.glob("keyframes/*.jpg")):
        shutil.copy(kf, d / kf.name)
    shutil.rmtree(d / "render", ignore_errors=True)
    shutil.rmtree(d / "qa", ignore_errors=True)
    (d / "voice.wav").unlink(missing_ok=True)
    report = {"name": name, "design": meta["design"], "scenes": meta["scene_types"],
              "duration": meta["duration_seconds"], "qa_blockers": check["blockers"]}
    print("SAMPLE", json.dumps(report))
    return report


def main() -> int:
    trap = T.by_title("Data Trap #2: round(2.5) is 2") or T.load()[0]
    ex = E.load()[0]
    reports = [one("data-trap", T.build_lesson(trap, trap.get("keyword", "TRAP")), False),
               one("explainer", E.build(ex), True)]
    (OUT / "report.json").write_text(json.dumps(reports, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
