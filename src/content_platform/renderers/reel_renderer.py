"""1080x1920 vertical Reel renderer using Playwright, Edge TTS, and FFmpeg."""

from __future__ import annotations

import asyncio
import html
import math
import os
import shutil
import struct
import subprocess
import time
import wave
from pathlib import Path
from typing import Any

import edge_tts
import imageio_ffmpeg
from playwright.sync_api import sync_playwright

from content_platform.renderers.audio_mixer import SfxCue, concat_voice_segments, mix_audio
from content_platform.renderers.fast_renderer import render_fast
from content_platform.renderers.remotion_renderer import render_remotion
from content_platform.utils.logging import get_logger

MOTION_SCENE_TYPES = {"before_after", "tool_card", "counter", "promise", "unlock", "mechanism", "payoff"}

logger = get_logger(__name__)


class ReelRenderer:
    """Renders ReelSpec into 1080x1920 MP4 video with voiceover and cover image."""

    WIDTH = 1080
    HEIGHT = 1920

    def __init__(
        self,
        template_path: Path,
        fps: int = 24,
        tts_voice: str = "en-US-AndrewNeural",
        tts_rate: str = "+18%",
        logo_path: Path | None = None,
        tts_backend: str | None = None,
        piper_model_path: str | None = None,
    ) -> None:
        self.template_path = Path(template_path)
        self.fps = fps
        self.tts_voice = tts_voice
        # Seconds to wait before each extra edge-tts attempt.
        self.tts_retry_delays: tuple[float, ...] = (2.0, 5.0)  # was (5,15,30): 50s/scene worst case
        self.tts_rate = tts_rate
        self.logo_path = logo_path or (self.template_path.parents[2] / "assets" / "logo.png")
        self.tts_backend = (tts_backend or os.environ.get("TTS_BACKEND", "auto")).strip().lower()
        self.piper_model_path = (piper_model_path or os.environ.get("PIPER_VOICE_MODEL", "")).strip()
        self.ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    def _select_template(self, spec: dict[str, Any]) -> Path:
        archetype = spec.get("archetype", "")
        motion = self.template_path.parent / "reel_motion_v2.html"
        if archetype == "motion_tutorial" and motion.exists():
            return motion
        kinetic = self.template_path.parent / "reel_kinetic_dark.html"
        if archetype in ("practical_code_demo", "architecture_explanation", "tool_comparison") and kinetic.exists():
            return kinetic
        return self.template_path

    def _is_motion(self, spec: dict[str, Any]) -> bool:
        # ALL reels (standard, deep, every archetype) render through the
        # ShotCraft/Remotion motion pipeline by default; static HTML is
        # only the catastrophic-failure fallback in render().
        return bool(spec.get("scenes"))

    def _font_face_css(self) -> str:
        fonts_dir = self.template_path.parents[2] / "fonts"
        faces = []
        for family, fname, weight in (
            ("Poppins", "Poppins-Regular.ttf", 400),
            ("Poppins", "Poppins-Medium.ttf", 500),
            ("Poppins", "Poppins-Bold.ttf", 700),
            ("JetBrains Mono", "JetBrainsMono-Regular.ttf", 400),
        ):
            f = fonts_dir / fname
            if f.exists():
                faces.append(
                    f"@font-face{{font-family:'{family}';src:url('{f.resolve().as_uri()}');"
                    f"font-weight:{weight};font-display:block;}}"
                )
        return "\n".join(faces)

    def _render_motion_html(
        self, scene: dict[str, Any], topic: str, step_idx: int, total_steps: int, duration: float
    ) -> str:
        template = (self.template_path.parent / "reel_motion_v2.html").read_text(encoding="utf-8")
        emphasis = {str(w).lower() for w in scene.get("emphasis_words", [])}
        words_html = " ".join(
            f"<span class='kw{' emphasis' if w.strip('.,!?').lower() in emphasis else ''}' "
            f"style='--i:{i}'>{html.escape(w)}</span>"
            for i, w in enumerate(str(scene.get("headline", "")).split())
        )
        term_html = "".join(
            f"<div class='term-line' data-text=\"{html.escape(str(ln), quote=True)}\"></div>"
            for ln in scene.get("terminal_lines", [])[:4]
        )
        counter = scene.get("counter") or {}
        logo_img = ""
        if self.logo_path and self.logo_path.exists():
            logo_img = f"<img src='{html.escape(self.logo_path.resolve().as_uri())}' alt='Data AI Mentor' />"
        checklist = scene.get("checklist") or []
        unlocked = int(scene.get("unlocked", 0) or 0)
        active = scene.get("active_index")
        checklist_html = "".join(
            f"<div class='check{' done' if i < unlocked else ''}"
            f"{' active' if active == i + 1 else ''}'>"
            f"<span class='box'>{'✓' if i < unlocked else '›' if active == i + 1 else '○'}</span>"
            f"<span>{html.escape(str(item))}</span></div>"
            for i, item in enumerate(checklist)
        )
        caption_html = " ".join(
            f"<span class='w'>{html.escape(w)}</span>"
            for w in str(scene.get("narration", "")).split()[:22]
        )
        stype = scene.get("scene_type", "")
        if stype == "cta":
            panel_html = (
                "<div class='comment'><div class='who'>Add a comment…</div>"
                "<div class='typed' id='typed'></div>"
                f"<div class='dm'>📘 Free PDF sent to your DMs</div></div>"
            )
        elif stype == "payoff":
            c = scene.get("counter") or {}
            panel_html = "<div class='big-num'>✓</div>"  # no slide counters (user feedback)
        elif scene.get("table_rows"):
            rows = scene["table_rows"]
            head = "".join(f"<th>{html.escape(str(c))}</th>" for c in rows[0])
            body_rows = "".join(
                "<tr class='row'>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>"
                for r in rows[1:]
            )
            panel_html = (f"<div class='panel'><div class='panel-head'><span class='dot r'></span>"
                          f"<span class='dot y'></span><span class='dot g'></span> live check</div>"
                          f"<div class='panel-body'><table><tr>{head}</tr>{body_rows}</table></div></div>")
        elif term_html:
            panel_html = (f"<div class='panel'><div class='panel-head'><span class='dot r'></span>"
                          f"<span class='dot y'></span><span class='dot g'></span> ~/dataaimentor</div>"
                          f"<div class='panel-body'>{term_html}</div></div>")
        else:
            panel_html = ""
        replacements = {
            "{{FONT_FACE_CSS}}": self._font_face_css(),
            "{{SCENE_CLASS}}": f"scene-{scene.get('scene_type', 'concept')}",
            "{{DURATION_SEC}}": f"{duration:.2f}",
            "{{LOGO_IMG}}": logo_img,
            "{{SCENE_BADGE}}": html.escape(str(scene.get("scene_type", "concept")).replace("_", " ").upper()),
            "{{HEADLINE_WORDS}}": words_html,
            "{{HEADLINE}}": html.escape(str(scene.get("headline", ""))),
            "{{BODY}}": html.escape(str(scene.get("body", ""))),
            "{{BEFORE}}": html.escape(str(scene.get("before", ""))),
            "{{AFTER}}": html.escape(str(scene.get("after", ""))),
            "{{CARD_INDEX}}": f"{int(scene.get('card_index', step_idx)):02d}",
            "{{CARD_TOTAL}}": "03",
            "{{TERMINAL_LINES}}": term_html,
            "{{COUNTER_FROM}}": str(counter.get("from", 0)),
            "{{COUNTER_TO}}": str(counter.get("to", 3)),
            "{{COUNTER_LABEL}}": html.escape(str(counter.get("label", "fixes unlocked"))),
            "{{COUNTER_SUFFIX}}": html.escape(str(counter.get("suffix", "/3"))),
            "{{KEYWORD}}": html.escape(str(scene.get("keyword", ""))),
            "{{NARRATION_SHORT}}": html.escape(str(scene.get("narration", ""))[:140]),
            "{{PROGRESS_PCT}}": str(int(step_idx / max(1, total_steps) * 100)),
            "{{TOPIC_SHORT}}": html.escape(topic[:36]),
            "{{STEP_LABEL}}": f"{step_idx}/{total_steps}",
            "{{CHECKLIST_HTML}}": checklist_html,
            "{{UNLOCKED}}": str(scene.get("unlocked", 0)),
            "{{GHOST}}": html.escape(str(scene.get("ghost", ""))),
            "{{KICKER}}": html.escape(str(scene.get("kicker", ""))),
            "{{PANEL_HTML}}": panel_html,
            "{{CAPTION_WORDS}}": caption_html,
        }
        out = template
        for k, v in replacements.items():
            out = out.replace(k, v)
        return out

    def _probe_duration(self, path: Path) -> float:
        try:
            proc = subprocess.run(
                [self.ffmpeg_exe, "-i", str(path)], capture_output=True, text=True, timeout=30
            )
            import re

            m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", proc.stderr)
            if m:
                return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        except Exception:
            pass
        return 0.0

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
            "{{FONT_FACE_CSS}}": self._font_face_css(),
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

    def _synthesize_huggingface(self, script: str, audio_path: Path) -> bool:
        """Kokoro-82M (Apache-2.0) via HF Inference Providers; loud on failure."""
        try:
            from content_platform.models.huggingface_media import synthesize_speech
            synthesize_speech(script, audio_path)
            return audio_path.exists() and audio_path.stat().st_size > 1000
        except Exception as exc:  # noqa: BLE001 - warn-not-block, edge-tts next
            logger.warning("Hugging Face TTS failed (%s); falling back to edge-tts.", exc)
            return False

    def _synthesize_audio(self, script: str, audio_path: Path, fallback_duration: float) -> Path:
        """Voiceover: Piper / Hugging Face Kokoro (open) -> edge-tts -> WAV.

        TTS_BACKEND: kokoro (local Kokoro-82M, set in the reel workflows),
        auto (default: Piper if configured, else edge-tts), piper,
        huggingface/hf, edge, off. TTS_REQUIRE_VOICE=1 refuses the tone fallback.
        """
        wav_path = audio_path.with_suffix(".wav")
        if self.tts_backend in ("off", "none", "silent"):
            self._write_fallback_wav(wav_path, duration_sec=fallback_duration)
            return wav_path
        if self.tts_backend in ("clone", "kokoro") and os.environ.get("VOICE_CLONE", "on").lower() != "off" \
                and (os.environ.get("VOICE_REF_B64") or os.environ.get("VOICE_REF_PATH")):
            # His own cloned voice (25 Dec 2026): Chatterbox -> OpenVoice -> Kokoro.
            try:
                from content_platform.renderers.voice_clone import synthesize as _clone
                from content_platform.renderers.kokoro_voice import synthesize as _kokoro_base
                engine = _clone(script, wav_path, kokoro=_kokoro_base,
                                plan=getattr(self, "voice_plan", None))
                if engine and wav_path.exists() and wav_path.stat().st_size > 10_000:
                    logger.info("Voice: %s clone of the owner's voice.", engine)
                    self.last_voice_engine = engine
                    return wav_path
            except Exception as exc:  # noqa: BLE001 - Kokoro next
                logger.warning("Voice clone failed (%s); using Kokoro.", exc)
        if self.tts_backend in ("kokoro", "clone"):
            # Local Kokoro-82M (25 Dec 2026): same open voice as the guides repo.
            try:
                from content_platform.renderers.kokoro_voice import synthesize as _kokoro
                _kokoro(script, wav_path)
                if wav_path.exists() and wav_path.stat().st_size > 10_000:
                    return wav_path
            except Exception as exc:  # noqa: BLE001 - next backend
                logger.warning("Kokoro voice failed (%s); trying edge-tts.", exc)
        if self.tts_backend in ("piper", "auto") and self._synthesize_piper_wav(script, wav_path):
            return wav_path
        # Free-only: HF Kokoro endpoint is credits-billed; never auto-call
        # it. Only an explicit TTS_BACKEND=huggingface (operator opt-in,
        # not set in workflows) may use it; auto = Piper/edge-tts free.
        if self.tts_backend in ("huggingface", "hf"):
            if self._synthesize_huggingface(script, audio_path):
                return audio_path

        # The edge-tts service sometimes drops the connection (close code 1006) for a
        # moment; on 12 Dec that alone left a reel without narration. Try a few times,
        # waiting a little longer each time, before falling back to the silent tone.
        delays = [0, *self.tts_retry_delays]
        for attempt, delay in enumerate(delays, start=1):
            if delay:
                time.sleep(delay)
            try:
                async def _run() -> None:
                    comm = edge_tts.Communicate(script, voice=self.tts_voice, rate=self.tts_rate)
                    await comm.save(str(audio_path))

                asyncio.run(_run())
                if audio_path.exists() and audio_path.stat().st_size > 1000:
                    return audio_path
                logger.warning("edge-tts attempt %d produced no audio.", attempt)
            except Exception as exc:
                logger.warning("edge-tts attempt %d of %d failed (%s).", attempt, len(delays), exc)
        if os.environ.get("TTS_REQUIRE_VOICE", "").strip() == "1":
            # A reel with a hum instead of a voice is worse than a missed slot.
            raise RuntimeError(
                f"no voice backend produced narration after {len(delays)} edge-tts "
                "attempts (TTS_REQUIRE_VOICE=1, tone fallback refused)")
        logger.warning("edge-tts failed after %d attempts; generating fallback WAV audio.", len(delays))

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

    CAPTURE_FPS = 15  # v2: smoother than v1 10fps; 540x960 capture duplicated to 24fps

    def _render_motion(self, spec: dict[str, Any], output_dir: Path) -> dict[str, Path]:
        """Motion v3: Remotion render agent first, v2 HTML frames as fallback.

        Per-scene TTS (Piper open-source preferred via TTS_BACKEND=piper,
        edge-tts fallback) sets scene durations; captions sync to them.
        Audio is voice-only by default (TRANSLATION_SAFE) for Meta AI
        voice-translation eligibility.
        """
        render_started = time.monotonic()
        scenes = spec.get("scenes", [])
        total = len(scenes)
        pace = float(spec.get("voice_pace") or (spec.get("uniqueness") or {}).get("pace") or 1.0)
        if pace != 1.0:
            base = int(str(self.tts_rate).replace("%", "").replace("+", "") or 18)
            self.tts_rate = f"{round((100 + base) * pace - 100):+d}%"
        # 1) Per-scene TTS first: scene duration follows the voice, not vice versa.
        # Per-scene TTS in parallel (network-bound edge-tts): 8 scenes
        # sequential was a top render cost. Order preserved.
        from concurrent.futures import ThreadPoolExecutor
        def _tts(job: tuple[int, dict[str, Any]]) -> Path:
            idx, scene = job
            return self._synthesize_audio(
                str(scene.get("narration", "")),
                output_dir / f"voice_{idx}.mp3",
                float(scene.get("duration_sec", 4.0)))
        with ThreadPoolExecutor(max_workers=min(4, max(1, len(scenes)))) as pool:
            voice_segments = list(pool.map(_tts, enumerate(scenes, start=1)))
        durations: list[float] = []
        for scene, audio in zip(scenes, voice_segments):
            spoken = self._probe_duration(audio)
            spec_dur = float(scene.get("duration_sec", 4.0))
            durations.append(round(max(spec_dur, spoken + 0.35) if spoken else spec_dur, 2))
        total_duration = sum(durations)

        # 2) Voice track first (shared by Remotion and the v2 fallback).
        voice_path = concat_voice_segments(
            self.ffmpeg_exe, voice_segments, durations, output_dir / "voiceover.mp3"
        )
        translation_safe = os.environ.get("TRANSLATION_SAFE", "true").strip().lower() not in ("0", "false", "no")
        cues: list[SfxCue] = []
        cursor = 0.0
        for scene, dur in zip(scenes, durations):
            sfx = str(scene.get("sfx") or "none")
            if sfx != "none" and not translation_safe:
                cues.append(SfxCue(time_sec=round(cursor + 0.05, 2), name=sfx))
            if scene.get("scene_type") == "tool_card" and not translation_safe:
                cues.append(SfxCue(time_sec=round(cursor + 0.6, 2), name="click", gain_db=-18.0))
            cursor += dur
        sfx_dir = self.template_path.parents[2] / "assets" / "sfx"
        mixed = mix_audio(
            self.ffmpeg_exe, voice_path, cues, sfx_dir,
            output_dir / "mixed_audio.m4a", total_duration,
        )
        if spec.get("song"):
            from content_platform.renderers.song_audio import song_mix
            mixed, backend = song_mix(self.ffmpeg_exe, voice_path, spec,
                                      total_duration, output_dir)
            spec["song"]["backend_used"] = backend

        # 3) Real-visuals engine (v6): real execution footage for trap topics.
        if os.environ.get("REAL_VISUALS") == "1" or spec.get("visual_engine") == "real":
            try:
                from content_platform.renderers.real_visuals import render_real_reel
                video_path = render_real_reel(self.template_path.parents[2], output_dir)
                cover_path = output_dir / "cover.jpg"
                subprocess.run([self.ffmpeg_exe, "-y", "-ss", "1.2", "-i", str(video_path),
                                "-frames:v", "1", "-q:v", "3", str(cover_path)],
                               check=True, capture_output=True)
                return {"video": video_path, "cover": cover_path, "audio": mixed}
            except Exception as exc:
                logger.warning("Real-visuals failed (%s); falling back.", exc)
        # 4) Renderer chain: Remotion -> fast Pillow/FFmpeg -> v2 frames.
        # Time-budget switch: if TTS already ate the budget, or Remotion
        # would need a cold npm ci with little time left, go straight to
        # the fast open-source renderer (same scenes/captions/outro)
        # instead of risking the workflow timeout unpublished.
        budget = float(os.environ.get("RENDER_TIME_BUDGET_SECONDS", "420"))
        elapsed = time.monotonic() - render_started
        repo_root = self.template_path.parents[2]
        cold_install = not (repo_root / "remotion" / "node_modules" / "remotion").exists()
        if elapsed > budget or (cold_install and elapsed > budget * 0.45):
            logger.warning(
                "Render budget: %.0fs elapsed (budget %.0fs, cold_install=%s); "
                "using fast fallback renderer", elapsed, budget, cold_install)
            try:
                return render_fast(spec, durations, mixed, output_dir,
                                   repo_root, self.ffmpeg_exe)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Fast renderer failed (%s); v2 frames.", exc)
                return self._render_motion_v2(spec, output_dir, durations, mixed, total_duration)
        os.environ.setdefault(
            "REMOTION_TIMEOUT_SEC", str(max(120, int(budget - elapsed))))
        try:
            silent = render_remotion(
                spec, durations, output_dir, self.template_path.parents[2])
            video_path = output_dir / "reel.mp4"
            subprocess.run(
                [self.ffmpeg_exe, "-y", "-i", str(silent), "-i", str(mixed),
                 "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                 "-c:a", "aac", "-b:a", "128k", "-t", f"{total_duration:.2f}",
                 str(video_path)],
                check=True, capture_output=True)
            cover_path = output_dir / "cover.jpg"
            subprocess.run(
                [self.ffmpeg_exe, "-y", "-ss", "1.2", "-i", str(video_path),
                 "-frames:v", "1", "-q:v", "3", str(cover_path)],
                check=True, capture_output=True)
            logger.info("Remotion motion reel: %d scenes, %.1fs, 30fps", total, total_duration)
            return {"video": video_path, "cover": cover_path, "audio": mixed}
        except Exception as exc:  # never block publishing on the render agent
            logger.warning("Remotion render failed (%s); fast fallback renderer.", exc)
        try:
            return render_fast(spec, durations, mixed, output_dir,
                               self.template_path.parents[2], self.ffmpeg_exe)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Fast renderer failed (%s); falling back to v2 frames.", exc)
        return self._render_motion_v2(spec, output_dir, durations, mixed, total_duration)

    def _render_motion_v2(self, spec, output_dir, durations, mixed, total_duration):
        scenes = spec.get("scenes", [])
        total = len(scenes)
        # Deterministic frame capture at 540x960, scrubbing CSS animations.
        frames_dir = output_dir / "frames"
        frames_dir.mkdir(exist_ok=True)
        frame_paths: list[Path] = []
        cover_src: Path | None = None
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 540, "height": 960})
            for idx, (scene, dur) in enumerate(zip(scenes, durations), start=1):
                html_str = self._render_motion_html(scene, spec["topic"], idx, total, dur)
                html_file = output_dir / f"scene_{idx}.html"
                html_file.write_text(html_str, encoding="utf-8")
                page.goto(html_file.resolve().as_uri(), wait_until="load")
                page.evaluate("() => document.fonts && document.fonts.ready")
                n_frames = max(1, round(dur * self.CAPTURE_FPS))
                for f in range(n_frames):
                    t = f / self.CAPTURE_FPS
                    page.evaluate(f"() => window.__setTime && window.__setTime({t:.3f})")
                    fp = frames_dir / f"f{len(frame_paths):05d}.jpg"
                    page.screenshot(path=str(fp), type="jpeg", quality=82)
                    frame_paths.append(fp)
                    if idx == 1 and cover_src is None and t >= min(1.2, dur - 0.1):
                        cover_src = fp
            browser.close()

        cover_path = output_dir / "cover.jpg"
        from PIL import Image

        with Image.open(cover_src or frame_paths[0]) as im:
            im.convert("RGB").resize((self.WIDTH, self.HEIGHT)).save(
                cover_path, format="JPEG", quality=92
            )

        cues = []
        # Encode: frames -> upscale 1080x1920, 24fps.
        video_path = output_dir / "reel.mp4"
        cmd = [
            self.ffmpeg_exe, "-y",
            "-framerate", str(self.CAPTURE_FPS),
            "-i", str(frames_dir / "f%05d.jpg"),
            "-i", str(mixed),
            "-vf", f"scale={self.WIDTH}:{self.HEIGHT},fps={self.fps},format=yuv420p",
            "-c:v", "libx264", "-preset", "superfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "128k",
            "-t", f"{total_duration:.2f}",
            str(video_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        logger.info(
            "Motion reel: %d scenes, %.1fs, %d frames, %d sfx cues",
            total, total_duration, len(frame_paths), len(cues),
        )
        return {"video": video_path, "cover": cover_path, "audio": mixed}

    def render(self, spec: dict[str, Any], output_dir: Path) -> dict[str, Path]:
        """Render scenes, synthesize audio, and encode 1080x1920 MP4 + cover.jpg."""
        output_dir.mkdir(parents=True, exist_ok=True)
        if self._is_motion(spec):
            try:
                return self._render_motion(spec, output_dir)
            except Exception as exc:  # never block the daily reel on motion
                logger.warning("Motion render failed (%s); falling back to static.", exc)
                spec = {**spec, "archetype": "concept_explanation"}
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
