"""Reel from the day's slides: Kokoro voice (owner: Kokoro for now), gentle zoom, captions on top."""
from __future__ import annotations

import os
import re
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from content_platform.ai_playbook.render import FONT_PAIRS, PALETTES, Look, font, vgrad

KOKORO_DIR = Path(os.environ.get("KOKORO_DIR", Path.home() / ".cache" / "kokoro"))
KOKORO_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")
VOICES = ["am_michael", "af_heart", "am_puck", "af_bella", "bm_george", "af_nicole"]
SAY = [(r"@?dataaimentor", "Data A.I. Mentor"), (r"\bAPI\b", "A P I"), (r"\bAI\b", "A.I."),
       (r"\bn8n\b", "n eight n"), (r"\bv0\b", "v zero"), (r"\bLLMs?\b", "L L M")]


def ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return "ffmpeg"


def spoken(text: str) -> str:
    for pat, rep in SAY:
        text = re.sub(pat, rep, text)
    return re.sub(r"\s+", " ", text).strip()


def _engine():
    from kokoro_onnx import Kokoro
    KOKORO_DIR.mkdir(parents=True, exist_ok=True)
    for name in KOKORO_FILES:
        path = KOKORO_DIR / name
        if not path.exists() or path.stat().st_size < 1_000_000:
            tmp = path.with_suffix(".part")
            urllib.request.urlretrieve(KOKORO_BASE + name, tmp)
            tmp.replace(path)
    return Kokoro(str(KOKORO_DIR / KOKORO_FILES[0]), str(KOKORO_DIR / KOKORO_FILES[1]))


def voice_lines(post: dict[str, Any]) -> tuple[list[str], list[str]]:
    n = post["n"]
    words = ["One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight"]
    lines = [f"{n} A.I. businesses you can start in {post['year']}, with the exact tools. "
             f"Comment {post['keyword']} for the free starter guide."]
    caps = [""]
    for i, idea in enumerate(post["ideas"]):
        tools = " and ".join(idea["tools"][:2])
        lines.append(f"{words[i]}. {idea['name']}. {idea['steps'][0]} Use {tools}.")
        caps.append(idea["short"])
    lines.append(f"Comment {post['keyword']}, and we'll send you the free first-week plan for all {n}. "
                 "Follow Data A.I. Mentor for more.")
    caps.append(f"Comment {post['keyword']} for the free guide")
    return lines, caps


def build_reel(post: dict[str, Any], look: Look, slides: list[Path], cover: Path, out: Path,
               work: Path, voice: str | None = None) -> dict[str, Any]:
    import numpy as np
    import soundfile as sf
    work.mkdir(parents=True, exist_ok=True)
    lines, caps = voice_lines(post)
    eng = _engine()
    voice = voice or VOICES[sum(map(ord, post["date"])) % len(VOICES)]
    durs = []
    for i, t in enumerate(lines):
        a, sr = eng.create(spoken(t), voice=voice, speed=1.1, lang="en-us")
        a = np.asarray(a, dtype=np.float32)
        if a.size < sr * 0.5 or float(np.abs(a).max()) < 0.01:
            raise RuntimeError(f"Kokoro gave silent audio for line {i}")
        pad = np.zeros(int(sr * 0.3), dtype=np.float32)
        a = np.concatenate([pad[: int(sr * .08)], a, pad])
        sf.write(work / f"v{i:02d}.wav", a, sr)
        durs.append(len(a) / sr)
    p = PALETTES[look.palette]
    fp = FONT_PAIRS[look.fonts]
    capf = font(fp[0], 30, fp[1])  # font() doubles sizes: 60px on the 1x reel frame
    segs = []
    ff = ffmpeg()
    for i in range(len(lines)):
        if i == 0:
            fr = Image.open(cover).convert("RGB").resize((1080, 1920), Image.LANCZOS)
        else:
            fr = vgrad(1080, 1920, *p["bg"])
            sl = Image.open(slides[i]).convert("RGB").resize((1080, 1350), Image.LANCZOS)
            fr.paste(sl, (0, 340))
            d = ImageDraw.Draw(fr)
            words, cur, rows = caps[i].split(), "", []
            for w_ in words:
                t = (cur + " " + w_).strip()
                if d.textlength(t, font=capf) <= 940:
                    cur = t
                else:
                    rows.append(cur)
                    cur = w_
            rows.append(cur)
            y = 250 - 38 * (len(rows[:2]) - 1)
            for row in rows[:2]:
                tw = d.textlength(row, font=capf)
                d.text(((1080 - tw) / 2, y), row, font=capf, fill=p["ink"])
                y += 76
        fpath = work / f"f{i:02d}.png"
        fr.save(fpath)
        dur = durs[i] + (1.0 if i == len(lines) - 1 else 0)
        n = int(dur * 30)
        subprocess.run([ff, "-y", "-loglevel", "error", "-loop", "1", "-i", str(fpath), "-i", str(work / f"v{i:02d}.wav"),
                        "-filter_complex",
                        f"[0:v]scale=2160:3840,zoompan=z='1+0.03*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s=1080x1920:fps=30,format=yuv420p[v];[1:a]apad,atrim=0:{dur:.3f}[a]",
                        "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "20", "-c:a", "aac", "-ar", "44100", "-ac", "2", str(work / f"s{i:02d}.mp4")], check=True)
        segs.append(work / f"s{i:02d}.mp4")
    (work / "list.txt").write_text("".join(f"file '{s}'\n" for s in segs))
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"),
                    "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", str(out)], check=True)
    return {"path": out, "seconds": round(sum(durs) + 1.0, 1), "voice": voice}
