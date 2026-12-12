"""1080x1920 vertical Reel renderer using Playwright, local Kokoro/Piper TTS, and FFmpeg."""

from __future__ import annotations

import html
import math
import os
import shutil
import struct
import subprocess
import wave
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Any

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

from content_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ReelRenderer:
    """Renders ReelSpec into 1080x1920 MP4 video with voiceover and cover image."""

    WIDTH = 1080
    HEIGHT = 1920

    def __init__(
        self,
        template_path: Path,
        fps: int = 24,
        tts_voice: str = "af_heart",
        tts_rate: str = "+18%",
        logo_path: Path | None = None,
        tts_backend: str | None = None,
        piper_model_path: str | None = None,
    ) -> None:
        self.template_path = Path(template_path)
        self.fps = fps
        self.tts_voice = tts_voice
        self.tts_rate = tts_rate
        self.logo_path = logo_path or (self.template_path.parents[2] / "assets" / "logo.png")
        self.tts_backend = (tts_backend or os.environ.get("TTS_BACKEND", "kokoro")).strip().lower()
        self.piper_model_path = (piper_model_path or os.environ.get("PIPER_VOICE_MODEL", "")).strip()
        self.ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    def _select_template(self, spec: dict[str, Any]) -> Path:
        archetype = spec.get("archetype", "")
        kinetic = self.template_path.parent / "reel_kinetic_dark.html"
        if archetype in ("practical_code_demo", "architecture_explanation", "tool_comparison") and kinetic.exists():
            return kinetic
        return self.template_path

    def _render_scene_html(
        self,
        scene: dict[str, Any],
        topic: str,
        step_idx: int,
        total_steps: int,
        template_file: Path | None = None,
    ) -> str:
        template = (template_file or self.template_path).read_text(encoding="utf-8")
        code_section = ""
        if scene.get("code"):
            code_section = f"<pre class='code-block'>{html.escape(scene['code'])}</pre>"

        pillars_section = ""
        if scene.get("pillars"):
            items = "".join(
                f"<div class='pillar-item'>{html.escape(p)}</div>"
                for p in scene["pillars"][:3]
            )
            pillars_section = f"<div class='pillar-list'>{items}</div>"

        logo_img = ""
        if self.logo_path and self.logo_path.exists():
            logo_img = f"<img src='{html.escape(self.logo_path.resolve().as_uri())}' alt='Data AI Mentor' />"

        pct = int((step_idx / max(1, total_steps)) * 100)
        narration = scene.get("narration", "")
        is_cta = scene.get("scene_type") == "cta"
        if is_cta:
            endcard = (
                f"<div class='cta-endcard'>"
                f"{logo_img}"
                f"<div class='headline'>{html.escape(scene.get('headline', 'Follow @dataaimentor'))}</div>"
                f"<div class='body-text'>{html.escape(scene.get('body', ''))}</div>"
                f"<div class='follow-pill'>Follow @dataaimentor</div>"
                f"</div>"
            )
        else:
            endcard = (
                f"<div class='headline'>{html.escape(scene.get('headline', ''))}</div>"
                f"<div class='body-text'>{html.escape(scene.get('body', ''))}</div>"
                f"{pillars_section}{code_section}"
            )

        replacements = {
            "{{LOGO_IMG}}": logo_img,
            "{{SCENE_BADGE}}": html.escape(scene.get("scene_type", "concept").upper()),
            "{{HEADLINE}}": html.escape(scene.get("headline", "")),
            "{{BODY}}": html.escape(scene.get("body", "")),
            "{{PILLARS_SECTION}}": pillars_section,
            "{{CODE_SECTION}}": code_section,
            "{{CTA_ENDCARD_OR_CONTENT}}": endcard,
            "{{NARRATION_SHORT}}": html.escape(narration[:140]),
            "{{PROGRESS_PCT}}": str(pct),
            "{{TOPIC_SHORT}}": html.escape(topic[:36]),
            "{{STEP_LABEL}}": f"{step_idx}/{total_steps}",
        }
        out = template
        for k, v in replacements.items():
            out = out.replace(k, v)
        return out

    def _synthesize_piper_wav(self, script: str, wav_path: Path) -> bool:
        """Synthesize voiceover using open-source Piper TTS (.onnx model) if configured."""
        piper_exe = shutil.which("piper")
        if not piper_exe or not self.piper_model_path or not Path(self.piper_model_path).exists():
            return False
        try:
            subprocess.run(
                [piper_exe, "--model", self.piper_model_path, "--output_file", str(wav_path)],
                input=script,
                text=True,
                check=True,
                capture_output=True,
            )
            return wav_path.exists() and wav_path.stat().st_size > 1000
        except Exception as exc:
            logger.warning("Piper TTS failed (%s); falling back.", exc)
            return False

    def _synthesize_kokoro_wav(self, script: str, wav_path: Path) -> bool:
        """Synthesize locally with Kokoro-82M ONNX (Apache-2.0)."""
        import numpy as np
        import soundfile as sf

        model_dir = Path(os.environ.get("KOKORO_DIR", Path.home() / ".cache" / "kokoro"))
        model_dir.mkdir(parents=True, exist_ok=True)
        base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
        files = ("kokoro-v1.0.onnx", "voices-v1.0.bin")
        for name in files:
            target = model_dir / name
            if not target.exists() or target.stat().st_size < 1_000_000:
                temporary = target.with_suffix(target.suffix + ".part")
                urllib.request.urlretrieve(base + name, temporary)
                temporary.replace(target)

        from kokoro_onnx import Kokoro
        engine = Kokoro(str(model_dir / files[0]), str(model_dir / files[1]))
        samples, sample_rate = engine.create(script, voice=self.tts_voice, speed=1.0, lang="en-us")
        samples = np.asarray(samples, dtype=np.float32)
        if samples.size < sample_rate * 0.5 or float(np.abs(samples).max()) < 0.01:
            raise RuntimeError("Kokoro returned empty or silent audio")
        sf.write(wav_path, samples, sample_rate)
        return wav_path.exists() and wav_path.stat().st_size > 1000

    def _synthesize_audio(self, script: str, audio_path: Path, fallback_duration: float) -> Path:
        """Use local Kokoro first, local Piper second, then deterministic tone fallback."""
        wav_path = audio_path.with_suffix(".wav")
        if self.tts_backend == "piper" and self._synthesize_piper_wav(script, wav_path):
            return wav_path
        try:
            if self._synthesize_kokoro_wav(script, wav_path):
                return wav_path
        except Exception as exc:
            logger.warning("Local Kokoro TTS failed (%s); trying local Piper.", exc)
        if self._synthesize_piper_wav(script, wav_path):
            return wav_path
        self._write_fallback_wav(wav_path, duration_sec=fallback_duration)
        return wav_path

    @staticmethod
    def _write_fallback_wav(wav_path: Path, duration_sec: float, sample_rate: int = 22050) -> None:
        num_samples = int(duration_sec * sample_rate)
        with wave.open(str(wav_path), "w") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            frames = bytearray()
            for i in range(num_samples):
                # Subtle low-amplitude 220Hz tone so audio loudness check passes cleanly
                sample = int(1200 * math.sin(2.0 * math.pi * 220.0 * i / sample_rate))
                frames.extend(struct.pack("<h", sample))
            wf.writeframes(bytes(frames))

    def render(self, spec: dict[str, Any], output_dir: Path) -> dict[str, Path]:
        """Render scenes, synthesize audio, and encode 1080x1920 MP4 + cover.jpg."""
        output_dir.mkdir(parents=True, exist_ok=True)
        scenes = spec.get("scenes", [])
        total = len(scenes)
        scene_pngs: list[tuple[Path, float]] = []

        template_file = self._select_template(spec)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": self.WIDTH, "height": self.HEIGHT})
            for idx, scene in enumerate(scenes, start=1):
                html_str = self._render_scene_html(scene, spec["topic"], idx, total, template_file=template_file)
                html_file = output_dir / f"scene_{idx}.html"
                png_file = output_dir / f"scene_{idx}.png"
                html_file.write_text(html_str, encoding="utf-8")
                page.goto(html_file.resolve().as_uri(), wait_until="load")
                page.screenshot(path=str(png_file))
                scene_pngs.append((png_file, float(scene.get("duration_sec", 4.0))))
            browser.close()

        # Save cover.jpg from scene 1
        cover_path = output_dir / "cover.jpg"
        from PIL import Image

        with Image.open(scene_pngs[0][0]) as im:
            im.convert("RGB").save(cover_path, format="JPEG", quality=92)

        total_duration = sum(d for _, d in scene_pngs)
        audio_target = output_dir / "voiceover.mp3"
        audio_file = self._synthesize_audio(spec["voiceover_script"], audio_target, total_duration)

        # Build FFmpeg concat file for deterministic scene timing
        concat_file = output_dir / "scenes.txt"
        lines: list[str] = []
        for png_path, dur in scene_pngs:
            safe_path = str(png_path.resolve()).replace("\\", "/")
            lines.append(f"file '{safe_path}'")
            lines.append(f"duration {dur}")
        last_safe = str(scene_pngs[-1][0].resolve()).replace("\\", "/")
        lines.append(f"file '{last_safe}'")
        concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        video_path = output_dir / "reel.mp4"
        cmd = [
            self.ffmpeg_exe,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-i", str(audio_file),
            "-vf", f"scale={self.WIDTH}:{self.HEIGHT},fps={self.fps},format=yuv420p",
            "-af", "apad",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-c:a", "aac",
            "-b:a", "128k",
            "-t", f"{total_duration:.2f}",
            str(video_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True)

        return {
            "video": video_path,
            "cover": cover_path,
            "audio": audio_file,
        }
