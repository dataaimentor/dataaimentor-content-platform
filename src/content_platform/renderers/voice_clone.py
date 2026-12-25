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
# Owner, 25 Dec 2026: "Only indus is good. Then kokoro." IndicF5 in his voice
# first, then plain Kokoro; Chatterbox and OpenVoice only when VOICE_ENGINES
# names them (e.g. "indicf5,chatterbox,openvoice").
DEFAULT_ENGINES = "indicf5"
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


def prepare_reference(workdir: Path, env: str = "VOICE_REF_B64",
                      name: str = "ref_clean.wav") -> Path | None:
    """Decode the clip in env (or VOICE_REF_PATH for the main clip) and clean
    it; None if absent."""
    raw_path = None
    b64 = os.environ.get(env, "").strip()
    if b64:
        try:
            data = base64.b64decode(b64, validate=False)
        except (binascii.Error, ValueError) as exc:
            logger.warning("%s is not valid base64 (%s).", env, exc)
            return None
        if len(data) < 2_000:
            logger.warning("%s is too short to be a voice clip.", env)
            return None
        raw_path = workdir / f"{name}.raw"
        raw_path.write_bytes(data)
    elif env == "VOICE_REF_B64" and os.environ.get("VOICE_REF_PATH"):
        raw_path = Path(os.environ["VOICE_REF_PATH"])
        if not raw_path.exists():
            return None
    else:
        return None
    ref = workdir / name
    proc = subprocess.run([_ffmpeg(), "-v", "error", "-y", "-i", str(raw_path), "-ac", "1",
                           "-af", CLEAN_FILTER, "-ar", "24000", str(ref)],
                          capture_output=True, text=True, timeout=120)
    if raw_path.parent == workdir:
        raw_path.unlink(missing_ok=True)
    if proc.returncode != 0 or not ref.exists() or ref.stat().st_size < 48_000:  # < ~1 s
        logger.warning("Voice reference could not be cleaned: %s", proc.stderr[-300:])
        return None
    return ref


def prepare_emotion_refs(workdir: Path) -> Path | None:
    """Clean the owner's per-mood clips (VOICE_REF_EXCITED_B64, ..._CURIOUS_,
    ..._CALM_, ..._SURPRISED_, ..._SERIOUS_) into workdir/refs/ref_<mood>.wav.
    Returns the folder when at least one exists (IndicF5 then switches clip
    line by line), else None and the main clip is used for every line."""
    from content_platform.renderers.expressive import EMOTIONS
    folder = workdir / "refs"
    folder.mkdir(exist_ok=True)
    found = 0
    for emo in EMOTIONS:
        if prepare_reference(folder, f"VOICE_REF_{emo.upper()}_B64", f"ref_{emo}.wav"):
            found += 1
    return folder if found else None


def _flat(path: Path) -> bool:
    """True when the made voice is monotone (owner: never robotic)."""
    try:
        from content_platform.renderers.prosody import is_monotone
        minimum = float(os.environ.get("VOICE_MIN_PITCH_SEMITONES", "1.0") or 1.0)
        return is_monotone(path, _ffmpeg(), minimum)
    except Exception:  # noqa: BLE001 - an unmeasurable voice is not rejected
        return False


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


def synthesize(script: str, wav_path: Path, kokoro=None, plan: list | None = None) -> str | None:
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
    import json as _json
    key = hashlib.sha256((script + _json.dumps(plan or [], sort_keys=True)).encode("utf-8")).hexdigest()[:16]
    for engine in ("indicf5", "chatterbox", "openvoice"):
        hit = cache_dir / f"{key}.{engine}.wav"
        if hit.exists() and hit.stat().st_size > 10_000:
            shutil.copyfile(hit, wav_path)
            return engine
    used = _synthesize_uncached(script, wav_path, kokoro, budget, plan)
    if used and wav_path.exists():
        cache_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(wav_path, cache_dir / f"{key}.{used}.wav")
    return used


def _synthesize_uncached(script: str, wav_path: Path, kokoro, budget: float,
                         plan: list | None = None) -> str | None:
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
        extra: list[str] = []
        if plan:
            # One mood and pause per line (owner: expressive, never robotic).
            import json as _json
            try:
                from content_platform.renderers.kokoro_voice import spoken as _sp
            except Exception:  # noqa: BLE001
                _sp = str
            plan_file = work / "plan.json"
            plan_file.write_text(_json.dumps([{**p, "text": _sp(p["text"])} for p in plan]),
                                 encoding="utf-8")
            extra = ["--plan", str(plan_file)]
            refs = prepare_emotion_refs(work)
            if refs is not None:
                extra += ["--ref-dir", str(refs)]
        # Order: VOICE_ENGINES (default IndicF5, then Chatterbox); OpenVoice
        # (Kokoro re-coloured) is the last clone before plain Kokoro.
        order = [e.strip() for e in os.environ.get(
            "VOICE_ENGINES", DEFAULT_ENGINES).split(",") if e.strip()]
        for mode in order:
            if mode not in ("indicf5", "chatterbox") or not _python_for(mode):
                continue
            if _run(["--mode", mode, "--ref", str(ref), "--text-file", str(text_file),
                     "--out", str(wav_path), "--budget", str(budget), *extra], budget + 240, mode):
                if _flat(wav_path):
                    logger.warning("%s voice came out flat (monotone); trying the next engine.", mode)
                    wav_path.unlink(missing_ok=True)
                    continue
                _tempo(wav_path)
                return mode
        if kokoro is not None and "openvoice" in order:
            base = work / "kokoro_base.wav"
            try:
                kokoro(script, base)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Kokoro base for OpenVoice failed (%s).", exc)
                return None
            if _run(["--mode", "openvoice", "--ref", str(ref), "--base", str(base),
                     "--out", str(wav_path)], 600):
                if _flat(wav_path):
                    logger.warning("OpenVoice came out flat (monotone); using Kokoro.")
                    wav_path.unlink(missing_ok=True)
                    return None
                return "openvoice"
    return None
