"""Local Kokoro-82M voice (Apache-2.0 weights via kokoro-onnx).

25 Dec 2026: edge-tts is refused from GitHub runners (close code 1006), and
the old fallback was a 220 Hz tone, so some reels went out with a hum and no
narration. Kokoro runs on the runner itself, free and open, the same voice
engine the guides repo uses. Model files come from the kokoro-onnx release
and are cached in ~/.cache/kokoro (the workflows cache that folder).
"""
from __future__ import annotations

import os
import re
import urllib.request
import wave
from functools import lru_cache
from pathlib import Path

KOKORO_DIR = Path(os.environ.get("KOKORO_DIR", Path.home() / ".cache" / "kokoro"))
RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")
DEFAULT_VOICE = os.environ.get("KOKORO_VOICE", "am_michael")
DEFAULT_SPEED = float(os.environ.get("KOKORO_SPEED", "1.08"))

# Say tech words the way people say them out loud.
PRONOUNCE: tuple[tuple[str, str], ...] = (
    (r"@?dataaimentor", "Data A I Mentor"),
    (r"\bETL\b", "E T L"), (r"\bELT\b", "E L T"), (r"\bAPIs\b", "A P Is"),
    (r"\bAPI\b", "A P I"), (r"\bLLMs\b", "L L Ms"), (r"\bLLM\b", "L L M"),
    (r"\bdbt\b", "D B T"), (r"\bCDC\b", "C D C"), (r"\bGCP\b", "G C P"),
    (r"\bAWS\b", "A W S"), (r"\bS3\b", "S 3"), (r"\bK8s\b", "Kubernetes"),
    (r"\bJSON\b", "jay son"), (r"\bOOM\b", "out of memory"),
    (r"->|→", " to "), (r"`", ""), (r">=", " greater than or equal to "),
    (r"<=", " less than or equal to "),
)


def spoken(text: str) -> str:
    out = str(text or "")
    for pattern, repl in PRONOUNCE:
        out = re.sub(pattern, repl, out)
    return re.sub(r"\s+", " ", out).strip()


def ensure_models(directory: Path = KOKORO_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name in MODEL_FILES:
        path = directory / name
        if not path.exists() or path.stat().st_size < 1_000_000:
            part = path.with_suffix(path.suffix + ".part")
            urllib.request.urlretrieve(RELEASE + name, part)  # noqa: S310 - fixed https URL
            part.replace(path)
    return directory


@lru_cache(maxsize=1)
def _engine():
    from kokoro_onnx import Kokoro  # imported lazily: optional dependency
    d = ensure_models()
    return Kokoro(str(d / MODEL_FILES[0]), str(d / MODEL_FILES[1]))


def synthesize(text: str, wav_path: Path, voice: str = DEFAULT_VOICE,
               speed: float = DEFAULT_SPEED) -> Path:
    """Write 16-bit mono WAV of the narration. Raises on silence or failure."""
    import numpy as np
    samples, sr = _engine().create(spoken(text), voice=voice, speed=speed, lang="en-us")
    samples = np.asarray(samples, dtype=np.float32)
    if samples.size < sr * 0.5 or float(np.abs(samples).max()) < 0.01:
        raise RuntimeError(f"Kokoro produced silent or empty audio for voice {voice}")
    peak = float(np.abs(samples).max())
    pcm = (samples / peak * 0.89 * 32767).astype("<i2")  # about -1 dBFS peak
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sr))
        wf.writeframes(pcm.tobytes())
    return wav_path
