"""Tagged sound-effect library for reels (25 Dec 2026).

Owner's rule: soft music under the whole reel, small cues (whoosh on scene
changes, pop on key terms), and meme-style reaction sounds at punchlines,
only CC0 / royalty-free or made by us. Never ripped film, TV or song audio.

Every reaction sound here is synthesised by this module (our own sound-alike,
no sample of anyone's recording), so it is ours to use. The CC0 files already
in assets/sfx (whoosh, ding, pop, click, riser; see LICENSES.md) are listed
too. More files can be added to assets/sfx/library.json; an entry without a
licence of CC0, royalty-free or self-made is ignored.
"""
from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np

SR = 44100
ASSETS = Path(__file__).resolve().parents[3] / "assets" / "sfx"
ALLOWED_LICENCES = {"cc0", "cc0 1.0", "royalty-free", "self-made"}


def _t(d: float) -> np.ndarray:
    return np.arange(int(d * SR)) / SR


def _env(n: int, a: float = 0.01, r: float = 0.3) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-3)) * np.exp(-np.maximum(0, t - a) / max(r, 1e-3))


def _formant(src: np.ndarray, freqs=(700, 1200, 2600), bw=120.0) -> np.ndarray:
    """Very small resonator bank: turns a buzz into an 'aah' vowel."""
    out = np.zeros_like(src)
    for f in freqs:
        r = np.exp(-np.pi * bw / SR); c = 2 * r * np.cos(2 * np.pi * f / SR)
        y1 = y2 = 0.0
        y = np.empty_like(src)
        for i, x in enumerate(src):
            y0 = x + c * y1 - r * r * y2
            y[i] = y0; y2, y1 = y1, y0
        out += y
    return out


def _buzz(f0: np.ndarray) -> np.ndarray:
    ph = 2 * np.pi * np.cumsum(f0) / SR
    return sum(np.sin(k * ph) / k for k in range(1, 18))


def faaah() -> np.ndarray:          # long falling "faaah" reaction
    t = _t(1.1)
    f0 = 260 * 2 ** (-t * 0.9) * (1 + 0.012 * np.sin(2 * np.pi * 5.5 * t))
    x = _formant(_buzz(f0)) + 0.05 * np.random.default_rng(1).standard_normal(t.size) * (t < 0.12)
    return x * _env(t.size, 0.08, 0.6)


def bruh() -> np.ndarray:           # low, flat "bruh"
    t = _t(0.45)
    x = _formant(_buzz(np.full(t.size, 95.0)), (500, 900, 2400))
    return x * _env(t.size, 0.03, 0.18)


def boom() -> np.ndarray:           # deep hit for a big reveal
    t = _t(1.2)
    return np.sin(2 * np.pi * (45 + 60 * np.exp(-t * 18)) * t) * np.exp(-t * 3.2)


def sad_trombone() -> np.ndarray:   # four falling notes, "wah wah"
    out = []
    for i, f in enumerate((294, 277, 262, 247)):
        d = 0.32 if i < 3 else 0.9
        t = _t(d)
        vib = 1 + (0.02 * np.sin(2 * np.pi * 6 * t) if i == 3 else 0)
        out.append(_formant(_buzz(np.full(t.size, f) * vib), (600, 1000, 2400)) * _env(t.size, 0.03, d * 0.7))
    return np.concatenate(out)


def buzzer() -> np.ndarray:         # wrong answer
    t = _t(0.6)
    return np.sign(np.sin(2 * np.pi * 110 * t)) * 0.4 * _env(t.size, 0.005, 0.5)


def correct() -> np.ndarray:        # two rising chimes
    out = []
    for f in (880, 1318):
        t = _t(0.25)
        out.append(np.sin(2 * np.pi * f * t) * np.exp(-t * 9))
    return np.concatenate(out)


def record_scratch() -> np.ndarray:
    t = _t(0.5)
    n = np.random.default_rng(2).standard_normal(t.size)
    sweep = np.sin(2 * np.pi * np.cumsum(300 + 1500 * np.abs(np.sin(2 * np.pi * 3 * t))) / SR)
    return (0.6 * n * sweep) * _env(t.size, 0.01, 0.25)


def dun_dun() -> np.ndarray:        # dramatic sting
    out = []
    for f, d in ((98, 0.35), (92.5, 0.35), (87.3, 1.0)):
        t = _t(d)
        out.append((np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * 2 * f * t)) * _env(t.size, 0.01, d * 0.6))
    return np.concatenate(out)


def crickets() -> np.ndarray:       # awkward silence
    t = _t(1.4)
    chirp = (np.sin(2 * np.pi * 4500 * t) * (np.sin(2 * np.pi * 30 * t) > 0.6)
             * (np.sin(2 * np.pi * 1.6 * t) > 0))
    return 0.3 * chirp


def tada() -> np.ndarray:           # major chord
    t = _t(1.0)
    return sum(np.sin(2 * np.pi * f * t) for f in (523, 659, 784, 1046)) * _env(t.size, 0.01, 0.5) / 3


SYNTH = {
    "faaah": (faaah, ["reaction", "fail", "punchline"]),
    "bruh": (bruh, ["reaction", "disbelief", "punchline"]),
    "boom": (boom, ["reveal", "emphasis"]),
    "sad_trombone": (sad_trombone, ["reaction", "fail"]),
    "buzzer": (buzzer, ["wrong"]),
    "correct": (correct, ["right", "fix"]),
    "record_scratch": (record_scratch, ["reaction", "twist"]),
    "dun_dun": (dun_dun, ["suspense", "reveal"]),
    "crickets": (crickets, ["reaction", "awkward"]),
    "tada": (tada, ["right", "win"]),
}
CC0_FILES = {"whoosh": ["transition"], "pop": ["key-term", "emphasis"], "ding": ["right"],
             "click": ["ui"], "riser": ["build-up"]}


def library() -> dict[str, dict]:
    """name -> {tags, licence, source}. Includes extra files from library.json
    only when their licence is CC0, royalty-free or self-made."""
    lib = {n: {"tags": tags, "licence": "self-made", "source": "synthesised by sfx_library.py"}
           for n, (_, tags) in SYNTH.items()}
    lib.update({n: {"tags": tags, "licence": "CC0 1.0", "source": "assets/sfx/LICENSES.md"}
                for n, tags in CC0_FILES.items()})
    extra = ASSETS / "library.json"
    if extra.exists():
        try:
            for name, e in json.loads(extra.read_text(encoding="utf-8")).items():
                if str(e.get("licence", "")).strip().lower() in ALLOWED_LICENCES and e.get("file"):
                    lib[name] = {"tags": list(e.get("tags") or []), "licence": e["licence"],
                                 "source": e.get("source", ""), "file": e["file"]}
        except (ValueError, AttributeError):
            pass
    return lib


def by_tag(tag: str) -> list[str]:
    return sorted(n for n, e in library().items() if tag in e["tags"])


def _write(path: Path, x: np.ndarray, peak: float = 0.7) -> Path:
    x = np.asarray(x, dtype=np.float64)
    fade = min(int(0.02 * SR), x.size // 4)
    if fade:
        x[-fade:] *= np.linspace(1, 0, fade)
    x = x / (np.abs(x).max() or 1) * peak
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return path


def materialise(names, out_dir: Path) -> Path:
    """Write the synthesised sounds (and copy any library.json files) into
    out_dir so audio_mixer can find them by name. Returns out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    lib = library()
    for n in set(names):
        if n in SYNTH and not (out_dir / f"{n}.wav").exists():
            _write(out_dir / f"{n}.wav", SYNTH[n][0]())
        elif n in CC0_FILES:
            for suf in (".mp3", ".wav"):
                src = ASSETS / f"{n}{suf}"
                if src.exists() and not (out_dir / src.name).exists():
                    (out_dir / src.name).write_bytes(src.read_bytes()); break
        elif lib.get(n, {}).get("file"):
            src = ASSETS / lib[n]["file"]
            if src.exists():
                (out_dir / f"{n}{src.suffix}").write_bytes(src.read_bytes())
    return out_dir


def cues_for(plan: list[dict], seconds: list[float], lead: float = 1.0,
             reaction: str | None = None, max_cues: int = 8):
    """Place cues on the reel timeline.

    plan: the expressive line plan (one entry per scene, CTA last);
    seconds: each scene's on-screen length; lead: seconds before scene 1
    (the poster). Whoosh on each scene change, pop on reveal/key-term
    lines, one reaction sound at the reveal (boom unless another is named),
    a chime on the fix. Quiet levels so the voice always leads."""
    from content_platform.renderers.audio_mixer import SfxCue
    cues, t, reacted = [], lead, False
    for i, (line, dur) in enumerate(zip(plan, seconds)):
        if i > 0:
            cues.append(SfxCue(max(0.0, t - 0.25), "whoosh", -20.0))
        emo, text = line.get("emotion"), line.get("text", "")
        if emo == "surprised" and not reacted:
            cues.append(SfxCue(t + 0.05, reaction or "boom", -16.0)); reacted = True
        elif text.startswith("See?"):
            cues.append(SfxCue(t + 0.1, "correct", -18.0))
        elif emo in ("excited", "serious") and i > 0:
            cues.append(SfxCue(t + 0.15, "pop", -20.0))
        t += dur
    return cues[:max_cues]
