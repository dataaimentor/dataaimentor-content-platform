"""Background music made by us, so there is nothing to license (25 Dec 2026).

A soft lo-fi bed (warm chord pad, gentle pulse and hi-hat ticks) synthesised
with numpy: each reel gets its own key, chord loop and tempo from a seed, and
it is mixed well under the voice with ffmpeg side-chain ducking. No sampled
or downloaded music, so no copyright or licence questions. BGM=off disables.
"""
from __future__ import annotations

import hashlib
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 44100
PROGRESSIONS = [  # semitone offsets of chord roots, minor-ish lo-fi loops
    [0, -4, -7, -2], [0, 5, -3, -5], [0, -5, -3, -7], [0, 3, -2, 5],
]


def _seed(key: str) -> int:
    return int(hashlib.sha256(str(key).encode()).hexdigest()[:8], 16)


def bed(duration: float, key: str = "reel") -> np.ndarray:
    s = _seed(key)
    rng = np.random.default_rng(s)
    bpm = 72 + s % 16
    beat = 60.0 / bpm
    base = 220.0 * 2 ** (((s // 7) % 7 - 3) / 12)          # key between F and C#
    prog = PROGRESSIONS[(s // 3) % len(PROGRESSIONS)]
    n = int(duration * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    bar = beat * 4
    for k in range(int(duration / bar) + 1):
        root = base * 2 ** (prog[k % len(prog)] / 12)
        a, b = int(k * bar * SR), min(n, int((k + 1) * bar * SR))
        if a >= n:
            break
        tt = t[a:b] - t[a]
        env = np.minimum(1, tt / 0.6) * np.minimum(1, (bar - tt) / 0.6)
        for ratio, amp in ((1, .22), (1.1892, .16), (1.4983, .14), (2, .06)):  # minor 7th-ish pad
            out[a:b] += amp * env * np.sin(2 * np.pi * root * ratio * tt + rng.random())
        out[a:b] += .10 * env * np.sin(2 * np.pi * root / 2 * tt)              # bass
    for k in range(int(duration / beat)):                                      # soft pulse + ticks
        a = int(k * beat * SR)
        L = min(int(.18 * SR), n - a)
        if L <= 0:
            break
        tt = np.arange(L) / SR
        out[a:a + L] += .18 * np.exp(-tt * 18) * np.sin(2 * np.pi * 55 * tt)
        h = int((k + .5) * beat * SR)
        if h + 800 < n:
            out[h:h + 800] += .03 * rng.standard_normal(800) * np.exp(-np.arange(800) / 120)
    fade = int(min(1.5, duration / 4) * SR)
    out[:fade] *= np.linspace(0, 1, fade); out[-fade:] *= np.linspace(1, 0, fade)
    return (out / (np.abs(out).max() or 1) * .6).astype(np.float32)


def _write(path: Path, x: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def mix_under(voice: Path, out: Path, key: str = "reel", ffmpeg: str = "ffmpeg") -> Path:
    """voice + music bed, ducked under speech; returns out (wav)."""
    probe = subprocess.run([ffmpeg, "-i", str(voice)], capture_output=True, text=True).stderr
    import re
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", probe)
    dur = (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else 40.0
    music = out.with_suffix(".bed.wav")
    _write(music, bed(dur + 0.5, key))
    filt = ("[1:a]volume=0.22[m];[m][0:a]sidechaincompress=threshold=0.03:ratio=8:"
            "attack=15:release=400[duck];[0:a][duck]amix=inputs=2:duration=first:"
            "dropout_transition=0,volume=2[out]")
    r = subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(voice), "-i", str(music),
                        "-filter_complex", filt, "-map", "[out]", "-ar", "44100", str(out)],
                       capture_output=True, text=True)
    music.unlink(missing_ok=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError(f"bgm mix failed: {r.stderr[-300:]}")
    return out
