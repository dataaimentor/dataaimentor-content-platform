"""Turn a voice note into the VOICE_REF_B64 secret text (25 Dec 2026).

Cleans the clip (rumble cut, noise reduced, pauses trimmed, loudness raised),
keeps the first 18 seconds, encodes it as small Opus and prints base64 that
fits GitHub's 48 KB secret limit. Never commit the clip or this output: the
repo is public and anyone could clone the voice from it.

  python scripts/make_voice_secret.py my_voice.m4a > VOICE_REF_B64.txt
"""
from __future__ import annotations

import base64
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.renderers.voice_clone import CLEAN_FILTER, _ffmpeg  # noqa: E402

LIMIT = 48_000


def make(src: Path, seconds: float = 18.0, kbps: int = 14) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "ref.opus"
        while True:
            subprocess.run([_ffmpeg(), "-v", "error", "-y", "-i", str(src), "-ac", "1",
                            "-af", CLEAN_FILTER, "-t", str(seconds), "-ar", "16000",
                            "-c:a", "libopus", "-b:a", f"{kbps}k", "-application", "voip",
                            str(out)], check=True)
            b64 = base64.b64encode(out.read_bytes()).decode()
            if len(b64) < LIMIT or seconds <= 8:
                return b64
            seconds -= 2


if __name__ == "__main__":
    text = make(Path(sys.argv[1]))
    if len(text) >= LIMIT:
        sys.exit("clip still over the 48 KB secret limit")
    print(text)
