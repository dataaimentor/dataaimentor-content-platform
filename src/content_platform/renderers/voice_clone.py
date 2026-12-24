"""Reels in Sathwik's own cloned voice (25 Dec 2026).

Order: Chatterbox (clones voice and accent from the reference clip) ->
OpenVoice V2 (re-colours the Kokoro narration to his timbre) -> plain Kokoro.
Both clone models are MIT licensed and run on GitHub's CPU runners.

The reference clip never lives in this public repo, because anyone could
clone his voice from it. The workflow passes it as the VOICE_REF_B64 secret
(base64 of a short Opus clip; scripts/make_voice_secret.py makes one under
GitHub's 48 KB secret limit). It is decoded to a temp file, cleaned (rumble
cut, noise reduced, pauses trimmed, loudness raised) and deleted after use.

The models run in their own venv (VOICE_CLONE_PYTHON) through
voice_clone_cli.py, because Chatterbox pins numpy<2 and Kokoro needs numpy>=2.
"""
from __future__ import annotations

import base64
import binascii
import logging
import os
import subprocess
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

CLI = Path(__file__).with_name("voice_clone_cli.py")
CLEAN_FILTER = ("highpass=f=80,lowpass=f=9000,afftdn=nr=14:nf=-50:tn=1,"
                "silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:"
                "stop_duration=0.6:stop_threshold=-45dB,loudnorm=I=-18:TP=-1.5:LRA=11,"
                "alimiter=limit=0.9")


def _ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return "ffmpeg"


def clone_python() -> str | None:
    py = os.environ.get("VOICE_CLONE_PYTHON", "").strip()
    return py if py and Path(py).exists() else None


def prepare_reference(workdir: Path) -> Path | None:
    """Decode VOICE_REF_B64 (or read VOICE_REF_PATH) and clean it; None if absent."""
    raw_path = None
    b64 = os.environ.get("VOICE_REF_B64", "").strip()
    if b64:
        try:
            data = base64.b64decode(b64, validate=False)
        except (binascii.Error, ValueError) as exc:
            logger.warning("VOICE_REF_B64 is not valid base64 (%s).", exc)
            return None
        if len(data) < 2_000:
            logger.warning("VOICE_REF_B64 is too short to be a voice clip.")
            return None
        raw_path = workdir / "ref_raw.bin"
        raw_path.write_bytes(data)
    elif os.environ.get("VOICE_REF_PATH"):
        raw_path = Path(os.environ["VOICE_REF_PATH"])
        if not raw_path.exists():
            return None
    else:
        return None
    ref = workdir / "ref_clean.wav"
    proc = subprocess.run([_ffmpeg(), "-v", "error", "-y", "-i", str(raw_path), "-ac", "1",
                           "-af", CLEAN_FILTER, "-ar", "24000", str(ref)],
                          capture_output=True, text=True, timeout=120)
    if raw_path.parent == workdir:
        raw_path.unlink(missing_ok=True)
    if proc.returncode != 0 or not ref.exists() or ref.stat().st_size < 48_000:  # < ~1 s
        logger.warning("Voice reference could not be cleaned: %s", proc.stderr[-300:])
        return None
    return ref


def _python_for(mode: str) -> str | None:
    if mode == "indicf5":
        py = os.environ.get("VOICE_INDICF5_PYTHON", "").strip()
        return py if py and Path(py).exists() else None
    return clone_python()


def _tempo(path: Path) -> None:
    """Speed delivery up without changing pitch (owner: Kokoro's pace is
    better). VOICE_TEMPO=1.0 leaves it as made."""
    tempo = float(os.environ.get("VOICE_TEMPO", "1.1") or 1.0)
    if abs(tempo - 1.0) < 0.01 or not path.exists():
        return
    tmp = path.with_suffix(".tempo.wav")
    r = subprocess.run([_ffmpeg(), "-v", "error", "-y", "-i", str(path), "-af",
                        f"atempo={tempo:.3f}", str(tmp)], capture_output=True, text=True)
    if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 10_000:
        tmp.replace(path)


def _run(args: list[str], timeout: float, mode: str = "chatterbox") -> bool:
    py = _python_for(mode)
    if not py:
        return False
    try:
        proc = subprocess.run([py, str(CLI), *args], capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        logger.warning("Voice clone timed out after %.0fs.", timeout)
        return False
    if proc.returncode != 0:
        logger.warning("Voice clone failed: %s", (proc.stderr or proc.stdout)[-600:])
        return False
    return True


def synthesize(script: str, wav_path: Path, kokoro=None) -> str | None:
    """Write wav_path in his voice. Returns the engine used, or None.

    kokoro(text, path) makes the base narration for the OpenVoice fallback."""
    if not clone_python() and not _python_for("indicf5"):
        logger.warning("No voice clone venv (VOICE_CLONE_PYTHON / VOICE_INDICF5_PYTHON); using Kokoro.")
        return None
    budget = float(os.environ.get("VOICE_CLONE_BUDGET_SECONDS", "600"))
    # The repair loop can render the same script several times; clone it once.
    import hashlib
    import shutil
    cache_dir = Path(os.environ.get("VOICE_CACHE_DIR")
                     or Path(tempfile.gettempdir()) / "voice-clone-cache")
    key = hashlib.sha256(script.encode("utf-8")).hexdigest()[:16]
    for engine in ("indicf5", "chatterbox", "openvoice"):
        hit = cache_dir / f"{key}.{engine}.wav"
        if hit.exists() and hit.stat().st_size > 10_000:
            shutil.copyfile(hit, wav_path)
            return engine
    used = _synthesize_uncached(script, wav_path, kokoro, budget)
    if used and wav_path.exists():
        cache_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(wav_path, cache_dir / f"{key}.{used}.wav")
    return used


def _synthesize_uncached(script: str, wav_path: Path, kokoro, budget: float) -> str | None:
    with tempfile.TemporaryDirectory(prefix="voice-") as tmp:
        work = Path(tmp)
        ref = prepare_reference(work)
        if ref is None:
            logger.warning("No voice reference (VOICE_REF_B64); using Kokoro.")
            return None
        try:
            from content_platform.renderers.kokoro_voice import spoken
            text = spoken(script)
        except Exception:  # noqa: BLE001
            text = script
        text_file = work / "script.txt"
        text_file.write_text(text, encoding="utf-8")
        # Order: VOICE_ENGINES (default IndicF5, then Chatterbox); OpenVoice
        # (Kokoro re-coloured) is the last clone before plain Kokoro.
        order = [e.strip() for e in os.environ.get(
            "VOICE_ENGINES", "indicf5,chatterbox").split(",") if e.strip()]
        for mode in order:
            if mode not in ("indicf5", "chatterbox") or not _python_for(mode):
                continue
            if _run(["--mode", mode, "--ref", str(ref), "--text-file", str(text_file),
                     "--out", str(wav_path), "--budget", str(budget)], budget + 240, mode):
                _tempo(wav_path)
                return mode
        if kokoro is not None:
            base = work / "kokoro_base.wav"
            try:
                kokoro(script, base)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Kokoro base for OpenVoice failed (%s).", exc)
                return None
            if _run(["--mode", "openvoice", "--ref", str(ref), "--base", str(base),
                     "--out", str(wav_path)], 600):
                return "openvoice"
    return None
