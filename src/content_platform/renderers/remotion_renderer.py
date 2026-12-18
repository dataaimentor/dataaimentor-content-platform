"""Render Agent: Remotion motion renderer (1080x1920, 30fps).

v1/v2 were HTML screenshots scrubbed through CSS — the user correctly
called them slideshows. Remotion renders real per-frame React animation:
springs, typing terminals, dropping table rows, scanning playheads,
counters, a walking mascot, acted-out CTA.

Contract: returns a silent MP4; the caller muxes the translation-safe
voice-only track. Any failure raises, and ReelRenderer falls back to the
v2 HTML renderer so publishing never blocks.

GitHub Actions: ubuntu-latest runners ship Node.js preinstalled, so no
workflow edit is needed (the Muse GitHub App cannot edit workflows).
Dependencies install on first use via `npm ci` inside remotion/; set
REMOTION_SKIP_INSTALL=1 when node_modules is already provisioned.
Env: MOTION_RENDERER=remotion|v2 (default remotion), REMOTION_TIMEOUT_SEC.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from content_platform.utils.logging import get_logger

logger = get_logger(__name__)


def remotion_dir(repo_root: Path) -> Path:
    return Path(os.environ.get("REMOTION_DIR", repo_root / "remotion"))


def build_props(spec: dict[str, Any], durations: list[float]) -> dict[str, Any]:
    scenes = []
    for scene, duration in zip(spec.get("scenes", []), durations):
        counter = scene.get("counter") or {}
        scenes.append({
            "type": str(scene.get("scene_type", "mechanism")),
            "headline": str(scene.get("headline", "")),
            "body": str(scene.get("body", "")),
            "narration": str(scene.get("narration", "")),
            "durationSec": round(float(duration), 3),
            "kicker": str(scene.get("kicker", "")),
            "ghost": str(scene.get("ghost", "DATA")),
            "checklist": [str(x) for x in scene.get("checklist", [])],
            "unlocked": int(scene.get("unlocked", 0) or 0),
            "activeIndex": scene.get("active_index"),
            "keyword": str(scene.get("keyword", "")),
            "terminalLines": [str(x) for x in scene.get("terminal_lines", [])][:5],
            "tableRows": [[str(c) for c in row] for row in scene.get("table_rows", [])],
            "counterTo": int(counter.get("to", len(scene.get("checklist", [])) or 3)),
            "emphasis": [str(x) for x in scene.get("emphasis_words", [])],
        })
    return {"topic": str(spec.get("topic", "")),
            "archetype": str(spec.get("archetype", "")),
            "handle": "@dataaimentor", "scenes": scenes}


def _run(cmd: list[str], cwd: Path, timeout: int) -> None:
    logger.info("Remotion: %s", " ".join(cmd[:6]))
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "")[-2000:]
        raise RuntimeError(f"{cmd[0]} exited {proc.returncode}: {tail}")


def render_remotion(
    spec: dict[str, Any],
    durations: list[float],
    output_dir: Path,
    repo_root: Path,
) -> Path:
    """Render silent motion MP4 via Remotion; raise on any failure."""
    if os.environ.get("MOTION_RENDERER", "remotion").strip().lower() == "v2":
        raise RuntimeError("MOTION_RENDERER=v2")
    node = shutil.which("node")
    npm = shutil.which("npm")
    npx = shutil.which("npx")
    if not (node and npm and npx):
        raise RuntimeError("Node.js not available for Remotion render")
    rdir = remotion_dir(repo_root)
    if not (rdir / "package.json").exists():
        raise RuntimeError(f"Remotion project missing at {rdir}")
    timeout = int(os.environ.get("REMOTION_TIMEOUT_SEC", "900"))
    if not (rdir / "node_modules" / "remotion").exists() and \
            os.environ.get("REMOTION_SKIP_INSTALL") != "1":
        install = ["ci"] if (rdir / "package-lock.json").exists() else ["install"]
        _run([npm, *install, "--no-audit", "--no-fund"], rdir, timeout)
    props_path = output_dir / "remotion-props.json"
    props_path.write_text(json.dumps(build_props(spec, durations)), encoding="utf-8")
    silent = output_dir / "remotion-silent.mp4"
    _run(
        [npx, "remotion", "render", "src/index.ts", "MotionReel",
         str(silent.resolve()), f"--props={props_path.resolve()}",
         "--codec=h264", "--crf=18", "--concurrency=4"],
        rdir, timeout,
    )
    if not silent.exists() or silent.stat().st_size < 100_000:
        raise RuntimeError("Remotion produced no usable video")
    return silent
