"""Render a content platform lesson with guides' template.html (Playwright + FFmpeg).

Same inputs and outputs as guides_lesson.renderer.render, so the pipeline,
frame QA and publishing path stay the same. The voice track is the one the
pipeline already made; each scene is timed by its own narration's share of
it, so the picture changes as the line changes (the old renderer gave every
scene a fixed length).
"""
from __future__ import annotations

import base64
import json
import os
import random
import subprocess
import zlib
from pathlib import Path

from content_platform.utils.ffmpeg_bin import ffmpeg as _ffmpeg_bin

from . import design as D
from .scenes import series_label, to_guides

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "template.html"
FONTS = ROOT / "fonts" / "guides"
LOGO = ROOT / "assets" / "logo.png"
MASCOT = ROOT / "assets" / "mascot" / "presenter.png"
HISTORY = ROOT / "data" / "registry" / "reel_designs.json"
ART_DIR = ROOT / "assets" / "art" / "library"
ART_CFG = ROOT / "config" / "art_library.json"
ART_TYPES = ("cover", "hook", "title", "points", "stat", "compare", "flow", "recap", "scenario")
RENDERER_ID = "guides_engine_v1"
W, H, FPS = 1080, 1920, 24
SAFE = {"top": 210, "bottom": 360, "left": 64, "right": 64}
MIN_FONT, MIN_CONTRAST = 30, 4.5


def recent_designs(limit: int = 8) -> list[dict]:
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))[-limit:]
    except Exception:
        return []


def remember(fp: dict) -> None:
    try:
        hist = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    except Exception:
        hist = []
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps((hist + [fp])[-30:], indent=1), encoding="utf-8")


def choose_design(seed: str, recent: list[dict] | None = None, explainer: bool = False) -> dict:
    """Guides' art-direction rules without a model: a lane away from recent
    reels, then guides' own variety and contrast checks."""
    recent = recent if recent is not None else recent_designs()
    rng = random.Random(seed)
    lane = D.allocate_lanes(1, recent, seed)[0]
    if explainer and lane["layout"] == "terminal":
        lane = {**lane, "layout": "cards", "mood": rng.choice(D.MOODS)}
    design = {
        "layout": lane["layout"], "font_pair": lane["font_pair"], "mood": lane["mood"],
        "background": rng.choice(D.BACKGROUNDS), "transition": rng.choice([t for t in D.TRANSITIONS if t != "cut"]),
        "caption_style": rng.choice(["karaoke", "reveal", "lower"]),
        "motion": "medium" if explainer else rng.choice(["medium", "punchy"]),
        "logo_corner": rng.choice(D.CORNERS),
        "base_hue": float(lane["base_hue"]), "accent_offset": float(rng.choice([120, 150, 180, 210])),
    }
    design, _ = D.enforce_variety(design, recent, seed)
    design["palette"] = D.build_palette(design["base_hue"], design["mood"], design["accent_offset"], MIN_CONTRAST)
    if min(design["palette"]["checks"].values()) < MIN_CONTRAST:
        design["mood"] = "dark"
        design["palette"] = D.build_palette(design["base_hue"], "dark", design["accent_offset"], MIN_CONTRAST)
    return design


def art_library() -> list[dict]:
    """Images made once on Kaggle's GPU (config/art_library.json), reused in
    new combinations with layouts, fonts, palettes and transitions."""
    try:
        items = json.loads(ART_CFG.read_text(encoding="utf-8"))["items"]
    except Exception:
        return []
    return [{**i, "path": ART_DIR / f"{i['name']}.jpg"} for i in items if (ART_DIR / f"{i['name']}.jpg").exists()]


def pick_art(plan: list[dict], topic: str, seed: str, library: list[dict] | None = None,
             max_images: int = 4) -> list[str | None]:
    """Cover always gets a picture; then every other text scene, up to
    max_images, each matched to the scene's words and never repeated."""
    import re as _re
    library = art_library() if library is None else library
    if not library or os.environ.get("REEL_ART", "on") == "off":
        return [None] * len(plan)
    rng = random.Random(seed)
    used, out, n = set(), [], 0
    for i, p in enumerate(plan):
        want = p["type"] == "cover" or (p["type"] in ART_TYPES and i % 2 == 0 and n < max_images)
        if not want:
            out.append(None)
            continue
        words = set(_re.findall(r"[a-z]+", (topic + " " + json.dumps(p["content"])).lower()))
        scored = [(len(words & set(a["tags"])) + rng.random() * 0.9, a) for a in library if a["name"] not in used]
        if not scored:
            out.append(None)
            continue
        best = max(scored, key=lambda x: x[0])[1]
        used.add(best["name"])
        out.append(best["path"].resolve().as_uri())
        n += 1
    return out


def _probe(audio: Path) -> float:
    r = subprocess.run([_ffmpeg_bin(), "-i", str(audio)], capture_output=True, text=True)
    import re
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def _envelope(audio: Path, total: float) -> list[float]:
    """Voice loudness 24 times a second, for the mascot's talking bob."""
    try:
        import numpy as np
        raw = subprocess.run([_ffmpeg_bin(), "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "24000",
                              "-f", "s16le", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
        hop = 1000
        rms = np.array([float(np.sqrt(np.mean(x[i:i + hop] ** 2))) for i in range(0, len(x), hop)] or [0.0])
        top = np.percentile(rms[rms > 0], 95) if (rms > 0).any() else 1.0
        env = np.convolve(np.clip(rms / top, 0, 1), np.ones(3) / 3, mode="same")
        return [round(float(v), 3) for v in env]
    except Exception:
        return []


def timings(narrations: list[str], total: float, lead: float = 0.0) -> list[dict]:
    """Split the voice track across scenes by each line's length."""
    weights = [max(12, len(n.strip())) + 18 for n in narrations]  # 18 ~ the pause after a line
    span = max(1.0, total - lead)
    out, cursor = [], lead
    for i, w in enumerate(weights):
        dur = span * w / sum(weights)
        start = 0.0 if i == 0 else cursor
        end = cursor + dur
        out.append({"start": round(start, 3), "end": round(end, 3),
                    "speech": [round(cursor, 3), round(max(cursor + 0.4, end - 0.35), 3)]})
        cursor = end
    out[-1]["end"] = round(total, 3)
    return out


def page_spec(lesson, plan: list[dict], tms: list[dict], total: float, design: dict,
              env: list[float], explainer: bool, art: list | None = None) -> dict:
    fonts = D.FONT_PAIRS[design["font_pair"]]
    return {
        "design": {**design, "fonts": list(fonts),
                   "font_urls": {f: (FONTS / D.FONT_FILES[f]).as_uri() for f in set(fonts)}},
        "logo": "data:image/png;base64," + base64.b64encode(LOGO.read_bytes()).decode(),
        "series_label": series_label(lesson, explainer),
        "scenes": [{"type": p["type"], "content": p["content"], "start": t["start"], "end": t["end"],
                    "speech": t["speech"], "words": p["narration"].split(),
                    "art": (art[i] if art else None), "mascot": p["mascot"]}
                   for i, (p, t) in enumerate(zip(plan, tms))],
        "duration": total, "safe": SAFE, "min_font": MIN_FONT, "min_contrast": MIN_CONTRAST,
        "mascot": ("data:image/png;base64," + base64.b64encode(MASCOT.read_bytes()).decode()) if MASCOT.exists() else None,
        "env": env, "fps": FPS,
    }


def render(lesson, out_dir: Path, audio_path: Path, scene_seconds: float = 5.0,
           poster_path=None, explainer: bool = False, design: dict | None = None) -> dict:
    """reel.mp4 + cover.jpg in guides' look. Fails closed with no voice."""
    from playwright.sync_api import sync_playwright

    audio_path = Path(audio_path)
    if not audio_path.exists() or audio_path.stat().st_size < 10_000:
        raise FileNotFoundError(f"voice audio missing/small: {audio_path} (fail-closed)")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    plan = to_guides(lesson, explainer)
    total = _probe(audio_path) or (2.0 + scene_seconds * len(plan))
    seed = f"{lesson.topic}|{zlib.crc32(str(lesson.topic).encode())}"
    design = design or choose_design(seed, explainer=explainer)
    tms = timings([p["narration"] for p in plan], total)
    art = pick_art(plan, str(lesson.topic), seed)
    spec = page_spec(lesson, plan, tms, total, design, _envelope(audio_path, total), explainer, art)
    frames = int(round(total * FPS))
    probe_at = {int((t["end"] - 0.25) * FPS): i for i, t in enumerate(tms)}
    keydir = out_dir / "keyframes"
    keydir.mkdir(exist_ok=True)
    video_only, video, cover = out_dir / "_video.mp4", out_dir / "reel.mp4", out_dir / "cover.jpg"
    enc = subprocess.Popen([_ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "image2pipe", "-vcodec", "mjpeg",
                            "-framerate", str(FPS), "-i", "-", "-vf", "scale=out_range=tv,format=yuv420p",
                            "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-color_range", "tv",
                            "-preset", "veryfast", "-crf", "20", "-r", str(FPS), str(video_only)],
                           stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    probes, fit_k = [], []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
            page.goto(TEMPLATE.as_uri(), wait_until="load")
            fit_k = page.evaluate("s => window.initReel(s)", spec)
            for f in range(frames):
                page.evaluate(f"window.renderAtTime({f / FPS:.4f})")
                jpg = page.screenshot(type="jpeg", quality=90)
                enc.stdin.write(jpg)
                if f in probe_at:
                    i = probe_at[f]
                    kf = keydir / f"scene_{i:02d}.jpg"
                    kf.write_bytes(jpg)
                    probes.append({"scene": i, "type": plan[i]["type"], "frame": str(kf),
                                   **page.evaluate("window.qaProbe()")})
                if f == min(frames - 1, int(0.25 * FPS)):
                    cover.write_bytes(jpg)
            browser.close()
    finally:
        enc.stdin.close()
        err = enc.stderr.read().decode(errors="replace")
        if enc.wait() != 0:
            raise RuntimeError("ffmpeg encode failed: " + err[-500:])
    r = subprocess.run([_ffmpeg_bin(), "-y", "-loglevel", "error", "-i", str(video_only), "-i", str(audio_path),
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart",
                        "-shortest", str(video)], capture_output=True, text=True)
    if r.returncode != 0 or not video.exists():
        raise RuntimeError("ffmpeg mux failed: " + r.stderr[-500:])
    video_only.unlink(missing_ok=True)
    fp = D.fingerprint(design)
    remember(fp)
    meta = {"renderer": RENDERER_ID, "cover": str(cover), "video": str(video),
            "thumb_offset_ms": 250, "share_to_feed": True, "poster_seconds": 0.0, "outro_seconds": 0.0,
            "poster_source": "guides_cover_scene", "duration_seconds": round(total, 2),
            "design": {**fp, "motion": design["motion"],
                       "palette": {k: design["palette"][k] for k in ("bg", "ink", "accent")}},
            "fit_k": fit_k, "probes": probes, "timings": tms,
            "scene_types": [p["type"] for p in plan],
            "art": [Path(a.replace("file://", "")).stem if a else None for a in art], **lesson.tags()}
    meta["renderer"] = RENDERER_ID
    (out_dir / "render_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def qa(meta: dict, out: Path) -> dict:
    """Frame QA for this renderer: guides' layout probe of every scene (text
    inside the safe zone, readable size, not clipped, contrast) plus the
    content platform checks on real frames and audio. The old pixel check on
    the top and bottom bands assumed a dark background, so it is replaced by
    the probe here."""
    from content_platform.guides_lesson.qa import qa_video
    base = qa_video(Path(meta["video"]), Path(out), duration=float(meta["duration_seconds"]))
    blockers = [b for b in base.get("blockers", []) if "safe zone" not in b]
    for p in meta.get("probes", []):
        for issue in p.get("issues", []):
            if issue.get("kind") in ("outside_safe_zone", "text_clipped", "low_contrast", "font_too_small"):
                blockers.append(f"scene {p['scene']} {p['type']}: {issue['kind']} '{issue.get('text', '')[:30]}'")
    return {**base, "blockers": blockers, "approved": not blockers}
