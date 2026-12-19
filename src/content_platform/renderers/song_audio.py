"""Free/open-source song audio backends. No paid/prepaid APIs, ever.

Chain: ACE-Step local CLI (Apache-2.0, lyrics->full song, if installed)
-> MusicGen/AudioCraft local (MIT code, instrumental, if importable)
-> procedural backing track (stdlib synthesis, always available in
GitHub Actions, no GPU) mixed under the free TTS chant. The backend
actually used is returned and recorded loudly in the spec/result.
"""
from __future__ import annotations

import logging
import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)
SR = 22050


def _try_ace_step(lyrics: str, style: str, out: Path, duration: float) -> bool:
    exe = shutil.which("ace-step") or shutil.which("acestep")
    if not exe:
        return False
    try:
        subprocess.run([exe, "--lyrics", lyrics, "--prompt", style,
                        "--duration", str(int(duration)), "--output", str(out)],
                       check=True, capture_output=True, timeout=600)
        return out.exists() and out.stat().st_size > 1000
    except Exception as exc:  # noqa: BLE001
        logger.warning("ACE-Step local failed (%s); next backend.", exc)
        return False


def _try_musicgen(style: str, out: Path, duration: float) -> bool:
    try:
        from audiocraft.models import MusicGen  # type: ignore
        from audiocraft.data.audio import audio_write  # type: ignore
    except Exception:
        return False
    try:
        model = MusicGen.get_pretrained("facebook/musicgen-small")
        model.set_generation_params(duration=min(30, int(duration)))
        wav = model.generate([style])
        audio_write(str(out.with_suffix("")), wav[0].cpu(), model.sample_rate,
                    strategy="loudness")
        return out.exists() and out.stat().st_size > 1000
    except Exception as exc:  # noqa: BLE001
        logger.warning("MusicGen local failed (%s); procedural backing.", exc)
        return False


def make_backing_track(genre: dict[str, Any], duration: float, out: Path) -> Path:
    """Genre-pattern backing: kick/hat/bass/chord stabs, stdlib only."""
    bpm = float(genre.get("bpm") or 120)
    beat = 60.0 / bpm
    pattern = str(genre.get("pattern") or "energetic")
    roots = [110.0, 87.31, 130.81, 98.0]  # A F C G
    n = int(duration * SR)
    frames = bytearray()
    for i in range(n):
        t = i / SR
        bar = int(t // (beat * 4)) % 4
        phase = (t % beat) / beat
        root = roots[bar]
        s = 0.0
        # kick on beats (DJ/energetic/rock every beat, folk 1&3, lofi sparse)
        kick_beats = {"dj": (0, 1, 2, 3), "energetic": (0, 1, 2, 3),
                      "rock": (0, 2), "folk": (0, 2), "hiphop": (0, 2),
                      "qawwali": (0, 1, 2, 3),
                      "lofi": (0,)}.get(pattern, (0, 2))
        if int(t // beat) % 4 in kick_beats:
            s += 0.55 * math.sin(2 * math.pi * (55 + 40 * math.exp(-phase * 9)) * t) * math.exp(-phase * 7)
        # hat offbeat
        # qawwali hand claps land on the offbeat like the hat
        if pattern in ("dj", "energetic", "hiphop", "qawwali") and 0.45 < phase < 0.6:
            s += 0.10 * math.sin(2 * math.pi * 7000 * t) * (1 - abs(phase - 0.5) * 8)
        # bass + chord stab
        s += 0.22 * math.sin(2 * math.pi * root * t)
        if phase < 0.35:
            for mult in (2, 2.52, 3):
                s += 0.07 * math.sin(2 * math.pi * root * mult * t) * (1 - phase / 0.35)
        fade = min(1.0, t / 0.4, max(0.0, (duration - t) / 0.8))
        frames += struct.pack("<h", int(max(-1, min(1, s * fade)) * 32767 * 0.8))
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(bytes(frames))
    return out


def song_mix(ffmpeg: str, voice: Path, spec: dict[str, Any],
             duration: float, output_dir: Path) -> tuple[Path, str]:
    """Return (mixed_audio_path, backend_used). Loud, never silent."""
    song = spec.get("song") or {}
    genre = song.get("genre") or {}
    lyrics = (song.get("lyrics") or {}).get("ace_step_lyrics", "")
    style = str(genre.get("style") or "energetic pop")
    full = output_dir / "song_full.wav"
    if _try_ace_step(lyrics, style, full, duration):
        logger.warning("SONG BACKEND: ace-step-local (open-source)")
        return full, "ace-step-local"
    inst = output_dir / "song_instrumental.wav"
    backend = "procedural-backing+free-tts-chant"
    if _try_musicgen(style, inst, duration):
        backend = "musicgen-audiocraft-local+free-tts-chant"
    else:
        make_backing_track(genre, duration, inst)
    logger.warning("SONG BACKEND: %s (free, no paid model)", backend)
    mixed = output_dir / "song_mixed.m4a"
    subprocess.run(
        [ffmpeg, "-y", "-i", str(voice), "-i", str(inst),
         "-filter_complex",
         "[0:a]volume=1.0[v];[1:a]volume=0.32,aloop=loop=-1:size=2e9[b];"
         "[v][b]amix=inputs=2:duration=first:dropout_transition=0[a]",
         "-map", "[a]", "-t", f"{duration:.2f}", "-c:a", "aac", str(mixed)],
        check=True, capture_output=True)
    return mixed, backend
