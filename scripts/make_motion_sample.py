"""Render a motion Reel sample THROUGH the platform (not by hand).

Chain: ReelGenerator (scriptwriter templates) -> MotionStudio agents
(topic scout, visual director, QA critics) -> ReelRenderer (voice agent
TTS + Remotion render agent, v2 fallback). Usage:

    PYTHONPATH=src python scripts/make_motion_sample.py [output_dir]
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from content_platform.agents.motion_studio import MotionStudio  # noqa: E402
from content_platform.core.state_manager import StateManager  # noqa: E402
from content_platform.generators.reel_generator import ReelGenerator  # noqa: E402
from content_platform.renderers.reel_renderer import ReelRenderer  # noqa: E402

BRIEF = {
    "topic": "Spark Out of Memory Errors and Disk Spill",
    "difficulty": "intermediate",
    "learning_objective": "Diagnose Spark OOM by spill and skew, not by adding memory.",
    "technical_explanation": "OOM usually means one partition is too big: skew or a wide shuffle.",
    "key_concepts": ["Partition skew", "Disk spill", "AQE skew join"],
    "common_mistakes": ["Just doubling executor memory and hoping."],
    "practical_example": {
        "explanation": "Enable AQE and salting for the hot key.",
        "code": "spark.conf.set('spark.sql.adaptive.enabled','true')\ndf.repartition(200)",
        "language": "python",
        "expected_output": "spill drops to zero",
    },
    "official_references": [{"url": "https://spark.apache.org/docs/latest/"}],
}


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "output" / "motion-sample"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        state = StateManager(data_dir=Path(tmp) / "data", schemas_dir=ROOT / "schemas")
        spec = ReelGenerator(state).generate(
            "cnt-motion-sample", BRIEF,
            {"hook": "Spark OOM? More memory won't fix it."},
            keyword="SPARKOOM", motion_mode=True,
        )
    spec = MotionStudio().run(spec, BRIEF)
    (out / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
    print("MotionStudio blockers:", spec["motion_studio"]["blockers"])
    renderer = ReelRenderer(ROOT / "templates" / "reels" / "reel_template.html")
    renderer.tts_retry_delays = ()
    rendered = renderer.render(spec, out)
    print("Rendered:", {k: str(v) for k, v in rendered.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
