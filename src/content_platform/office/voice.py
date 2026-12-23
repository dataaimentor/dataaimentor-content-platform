"""Per-agent voice: Kokoro TTS primary, Piper/espeak-ng fallback, Whisper STT.

All open-source/free, local weights only (no paid inference, no HF credits).
Dry-run always produces a script + a WAV: real TTS if a local engine is
installed, otherwise a labelled silent WAV so timing/queue logic is testable
and nobody mistakes silence for speech.
"""
from __future__ import annotations
import heapq, importlib.util, itertools, json, math, os, shutil, struct, subprocess, wave
from pathlib import Path
from typing import Any

# Distinct Kokoro voice per agent (am_/af_/bm_/bf_ = local Kokoro-82M voices)
AGENT_VOICES = {
    "topic_scout": "am_adam", "opportunity_scout": "af_bella", "hook_agent": "am_michael",
    "scriptwriter": "af_nicole", "visual_director": "bf_emma", "uniqueness_agent": "am_eric",
    "storyboard_agent": "bm_george", "motion_agent": "af_sarah", "voice_agent": "am_michael",
    "typography_agent": "bf_isabella", "caption_cta": "af_heart", "pdf_agent": "bm_lewis",
    "qa_critic": "am_fenrir", "frame_qa_critic": "af_aoede", "publisher_agent": "am_puck",
    "archivist_agent": "bm_daniel", "fact_check": "am_onyx", "palette_agent": "af_kore",
    "community_agent": "af_alloy", "analytics_feedback": "am_echo", "ceo": "human",
}
PRIORITY = {"ceo": 0, "blocker": 1, "manager": 2, "agent": 3}

class InterruptionQueue:
    """CEO > blocker > manager > agent; FIFO inside a priority."""
    def __init__(self) -> None:
        self._heap: list = []; self._seq = itertools.count()
    def push(self, agent: str, text: str, kind: str = "agent") -> None:
        heapq.heappush(self._heap, (PRIORITY.get(kind, 3), next(self._seq), agent, text, kind))
    def pop(self) -> dict[str, Any] | None:
        if not self._heap: return None
        _, _, agent, text, kind = heapq.heappop(self._heap)
        return {"agent": agent, "text": text, "kind": kind,
                "voice": AGENT_VOICES.get(agent, "am_michael")}
    def drain(self) -> list[dict[str, Any]]:
        out = []
        while (item := self.pop()): out.append(item)
        return out
    def __len__(self) -> int: return len(self._heap)

def kokoro_paths() -> tuple[Path, Path] | None:
    """Local Kokoro-82M weights: env override, else models/kokoro/."""
    model = os.environ.get("KOKORO_MODEL", "")
    voices = os.environ.get("KOKORO_VOICES", "")
    if model and voices and Path(model).exists() and Path(voices).exists():
        return Path(model), Path(voices)
    base = Path(os.environ.get("KOKORO_DIR", "models/kokoro"))
    m, v = base / "kokoro-v1.0.onnx", base / "voices-v1.0.bin"
    if m.exists() and v.exists():
        return m, v
    onnx = sorted(base.glob("*.onnx")) if base.is_dir() else []
    bins = sorted(base.glob("voices*.bin")) if base.is_dir() else []
    return (onnx[0], bins[0]) if onnx and bins else None

def piper_model() -> Path | None:
    m = Path(os.environ.get("PIPER_MODEL",
                            "models/piper/en_US-lessac-medium.onnx"))
    return m if m.exists() else None

def tts_engine() -> str:
    # Honest detection: an engine counts only if it can actually run.
    # (Previously a bare models/kokoro dir selected a missing `kokoro`
    # CLI and synthesize() crashed instead of falling back.)
    if kokoro_paths() and importlib.util.find_spec("kokoro_onnx"):
        return "kokoro-onnx"
    if shutil.which("kokoro"): return "kokoro"
    if shutil.which("piper") and piper_model(): return "piper"
    if shutil.which("espeak-ng"): return "espeak-ng"
    if shutil.which("espeak"): return "espeak"
    return "none-labelled-silent"

_KOKORO = None
def _kokoro_onnx_synth(voice: str, text: str, out: Path) -> None:
    global _KOKORO
    if _KOKORO is None:
        from kokoro_onnx import Kokoro
        model, voices = kokoro_paths()
        _KOKORO = Kokoro(str(model), str(voices))
    samples, rate = _KOKORO.create(text, voice=voice, speed=1.0, lang="en-us")
    try:
        import numpy as np
        pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    except ImportError:  # pure-python fallback, slower but dependency-free
        pcm = b"".join(struct.pack("<h", int(max(-1, min(1, x)) * 32767))
                       for x in samples)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(pcm)

def _silent_wav(path: Path, seconds: float, rate: int = 16000) -> None:
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"\x00\x00" * frames)

def _tone_wav(path: Path, seconds: float, freq: int = 440, rate: int = 16000) -> None:
    # Audible placeholder ONLY for dry-run timing checks, labelled in manifest.
    frames = int(seconds * rate)
    data = b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * freq * i / rate)))
                    for i in range(frames))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(data)

def synthesize(agent: str, text: str, out: str | Path) -> dict[str, Any]:
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    engine, voice = tts_engine(), AGENT_VOICES.get(agent, "am_michael")
    seconds = max(1.0, len(text.split()) / 2.5)  # ~150 wpm
    error = ""
    try:
        if engine == "kokoro-onnx":
            _kokoro_onnx_synth(voice, text, out)
        elif engine in {"espeak-ng", "espeak"}:
            subprocess.run([engine, "-v", "en", "-s", "160", "-w", str(out), text],
                           check=True, timeout=60, capture_output=True)
        elif engine == "piper":
            subprocess.run(["piper", "--model", str(piper_model()),
                            "--output_file", str(out)],
                           input=text.encode(), check=True, timeout=120,
                           capture_output=True)
        elif engine == "kokoro":
            subprocess.run(["kokoro", "--voice", voice, "--output", str(out), text],
                           check=True, timeout=180, capture_output=True)
        else:
            _tone_wav(out, seconds)
    except Exception as exc:  # never crash a standup on one bad engine
        error = f"{engine} failed: {exc}"
        engine = "none-labelled-silent"
        _tone_wav(out, seconds)
    return {"agent": agent, "voice": voice, "engine": engine, "text": text,
            "wav": str(out), "seconds": round(seconds, 1),
            "error": error,
            "label": "real-tts" if engine != "none-labelled-silent"
                     else "DRY-RUN placeholder tone, install Kokoro/Piper/espeak-ng for speech"}

def transcribe(wav: str | Path) -> dict[str, Any]:
    """Whisper STT (local open weights) if installed; honest unavailable else."""
    exe = shutil.which("whisper") or shutil.which("whisper-cpp") or shutil.which("main")
    if not exe:
        return {"ok": False, "engine": "none",
                "error": "Whisper not installed on host; CEO chat/GitHub directive intake still works"}
    r = subprocess.run([exe, str(wav), "--model", "base", "--output_format", "txt"],
                       capture_output=True, text=True, timeout=600)
    return {"ok": r.returncode == 0, "engine": "whisper", "stdout": r.stdout[-2000:]}

def standup_voice_dry_run(turns: list[dict[str, Any]], out_dir: str | Path) -> dict[str, Any]:
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    q = InterruptionQueue()
    for t in turns:
        q.push(t["agent"], t["text"], t.get("kind", "agent"))
    manifest = []
    for i, item in enumerate(q.drain()):
        manifest.append(synthesize(item["agent"], item["text"],
                                   out_dir / f"{i:02d}-{item['agent']}.wav"))
    script = "\n".join(f"[{m['agent']} voice={m['voice']} engine={m['engine']}] {m['text']}"
                       for m in manifest)
    (out_dir / "standup-voice-script.txt").write_text(script + "\n", encoding="utf-8")
    (out_dir / "standup-voice-manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8")
    return {"turns": len(manifest), "engine": tts_engine(), "manifest": manifest,
            "script": str(out_dir / "standup-voice-script.txt")}
