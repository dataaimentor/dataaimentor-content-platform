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
import urllib.request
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
            "recipe": str(scene.get("shot_recipe", "")),
            "recipeCategory": str(scene.get("shot_category", "")),
            "receipt": scene.get("receipt") or None,
        })
    u = spec.get("uniqueness") or {}
    return {"topic": str(spec.get("topic", "")),
            "archetype": str(spec.get("archetype", "")),
            "handle": "@dataaimentor", "scenes": scenes,
            "format": str(spec.get("format") or u.get("format") or ""),
            "palette": u.get("palette") or None,
            "fontPair": u.get("font_pair") or None,
            "layout": str(u.get("layout") or "left-hero"),
            "mascot": str(u.get("mascot") or "orb"),
            "ctaVariant": str(u.get("cta") or "comment-thread"),
            "comboId": str(u.get("combo_id") or ""),
            "stickerPack": str(u.get("sticker_pack") or "none"),
            "stickerSeed": int(u.get("sticker_seed") or 0),
            "maxStickersPerScene": int(u.get("max_stickers_per_scene") or 2),
            "theme": str(u.get("theme") or "dark"),
            "category": str(spec.get("category") or
                            spec.get("archetype", "").replace("_", " ")).title()}


def _run(cmd: list[str], cwd: Path, timeout: int) -> None:
    logger.info("Remotion: %s", " ".join(cmd[:6]))
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "")[-2000:]
        raise RuntimeError(f"{cmd[0]} exited {proc.returncode}: {tail}")


# OFL fonts rotated by the uniqueness engine. Binary TTFs cannot ride the
# connector snapshot push, so missing files are fetched once from the
# google/fonts repo (OFL) before render; committed copies win when present.
_FONT_URLS = {
    "SpaceGrotesk.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf",
    "Archivo.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/archivo/Archivo%5Bwdth%2Cwght%5D.ttf",
    "Sora.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/sora/Sora%5Bwght%5D.ttf",
    "Manrope.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/manrope/Manrope%5Bwght%5D.ttf",
    "IBMPlexMono-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/ibmplexmono/IBMPlexMono-Regular.ttf",
    "IBMPlexMono-Bold.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/ibmplexmono/IBMPlexMono-Bold.ttf",
    # Marker-display pairings (@elevatedecodes), OFL.
    "Caveat.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/caveat/Caveat%5Bwght%5D.ttf",
    "PatrickHand.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/patrickhand/PatrickHand-Regular.ttf",
}


# Committed OFL fallbacks: FontFace family names are assigned in
# remotion/src/fonts.ts, so Poppins/JetBrains bytes under a missing
# family's filename render correctly (different look, never a crash).
_FONT_FALLBACKS = {
    "SpaceGrotesk.ttf": "Poppins-Bold.ttf", "Archivo.ttf": "Poppins-Bold.ttf",
    "Sora.ttf": "Poppins-Bold.ttf", "Manrope.ttf": "Poppins-Regular.ttf",
    "IBMPlexMono-Regular.ttf": "JetBrainsMono-Regular.ttf",
    "IBMPlexMono-Bold.ttf": "JetBrainsMono-Regular.ttf",
    "Caveat.ttf": "Poppins-Bold.ttf", "PatrickHand.ttf": "Poppins-Bold.ttf",
}


def ensure_fonts(repo_root: Path, retries: int | None = None) -> list[str]:
    """Fetch missing OFL fonts with retry/backoff; on failure copy the
    committed fallback font and warn — never block the render.
    Returns names that fell back (ops playbook: font_fetch)."""
    import time
    fonts_dir = repo_root / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    attempts = retries if retries is not None else int(
        os.environ.get("FONT_FETCH_RETRIES", "2"))
    fell_back: list[str] = []
    # Fetch missing fonts concurrently first (8 sequential downloads with
    # retries was minutes on a cold runner); loop below then only handles
    # fallbacks for whatever is still missing.
    _missing = [(n, u) for n, u in _FONT_URLS.items()
                if not ((fonts_dir / n).exists()
                        and (fonts_dir / n).stat().st_size > 10_000)]
    if _missing:
        from concurrent.futures import ThreadPoolExecutor
        def _fetch(item: tuple[str, str]) -> None:
            n, u = item
            for _try in range(attempts):
                try:
                    urllib.request.urlretrieve(u, fonts_dir / n)  # noqa: S310
                    return
                except Exception:  # noqa: BLE001 - fallback loop handles it
                    if _try + 1 < attempts:
                        time.sleep(2)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(_fetch, _missing))
    for name, url in _FONT_URLS.items():
        dest = fonts_dir / name
        if dest.exists() and dest.stat().st_size > 10_000:
            continue
        for attempt in range(1, attempts + 1):
            try:
                urllib.request.urlretrieve(url, dest)  # noqa: S310 - fixed OFL URLs
                logger.info("Fetched OFL font %s", name)
                break
            except Exception as exc:  # noqa: BLE001
                logger.warning("Font fetch %s attempt %d/%d failed (%s)",
                               name, attempt, attempts, exc)
                if attempt < attempts:
                    time.sleep(min(2 ** attempt, 4))
        else:
            fallback = fonts_dir / _FONT_FALLBACKS.get(name, "Poppins-Regular.ttf")
            if fallback.exists() and fallback.stat().st_size > 10_000:
                shutil.copyfile(fallback, dest)
                fell_back.append(name)
                logger.warning("Font %s fell back to %s (render continues)",
                               name, fallback.name)
            else:
                logger.warning("Font %s missing and no fallback; Remotion "
                               "will fail and v2 renderer takes over", name)
    return fell_back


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
    ensure_fonts(repo_root)
    rdir = remotion_dir(repo_root)
    if not (rdir / "package.json").exists():
        raise RuntimeError(f"Remotion project missing at {rdir}")
    timeout = int(os.environ.get("REMOTION_TIMEOUT_SEC", "420"))  # was 900: alone could eat the 15-min job
    if not (rdir / "node_modules" / "remotion").exists() and \
            os.environ.get("REMOTION_SKIP_INSTALL") != "1":
        install = ["ci"] if (rdir / "package-lock.json").exists() else ["install"]
        _run([npm, *install, "--no-audit", "--no-fund", "--prefer-offline"], rdir, min(timeout, 300))
    props_path = output_dir / "remotion-props.json"
    props_path.write_text(json.dumps(build_props(spec, durations)), encoding="utf-8")
    silent = output_dir / "remotion-silent.mp4"
    _run(
        [npx, "remotion", "render", "src/index.ts", "MotionReel",
         str(silent.resolve()), f"--props={props_path.resolve()}",
         "--codec=h264", "--crf=21", f"--concurrency={min(8, (os.cpu_count() or 4))}"],
        rdir, timeout,
    )
    if not silent.exists() or silent.stat().st_size < 100_000:
        raise RuntimeError("Remotion produced no usable video")
    return silent
