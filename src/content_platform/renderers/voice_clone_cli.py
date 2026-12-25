"""Voice clone worker, run in its own venv (VOICE_CLONE_PYTHON).

Kept free of content_platform imports on purpose: Chatterbox pins numpy<2
and torch, which would clash with the main env's Kokoro (numpy>=2), so the
workflow installs these models in a separate venv and the pipeline calls
this script as a subprocess.

  chatterbox: speak the text in the reference speaker's voice and accent
              (Chatterbox, MIT, Resemble AI).
  openvoice:  re-colour an existing narration (Kokoro) to the reference
              speaker's timbre (OpenVoice V2 tone converter, MIT, MyShell).

Exit code 0 and a non-silent 16-bit mono WAV at --out, or non-zero.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path


def _sentences(text: str, limit: int = 260) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    out: list[str] = []
    for p in parts:
        while len(p) > limit:
            cut = p.rfind(",", 0, limit)
            cut = cut if cut > 40 else limit
            out.append(p[: cut + 1].strip()); p = p[cut + 1:].strip()
        if p:
            out.append(p)
    return out


def _write(path: Path, samples, sr: int) -> None:
    import numpy as np
    import soundfile as sf
    a = np.asarray(samples, dtype="float32").reshape(-1)
    if a.size == 0 or float(np.abs(a).max()) < 1e-3:
        raise RuntimeError("clone produced silence")
    sf.write(str(path), a, sr, subtype="PCM_16")


# Mood -> Chatterbox expressiveness (0.5 is neutral). Kept in step with
# content_platform/renderers/expressive.py (this worker can't import it).
EXAGGERATION = {"excited": 0.7, "surprised": 0.65, "curious": 0.5, "serious": 0.38, "calm": 0.3}


def _lines(text: str, plan: list | None, limit: int):
    """[(sentence, mood or None, pause seconds)] from the plan, else the text."""
    if not plan:
        return [(s, None, 0.08) for s in _sentences(text, limit)]
    out = []
    for p in plan:
        sents = _sentences(str(p.get("text", "")), limit)
        for j, s in enumerate(sents):
            last = j == len(sents) - 1
            out.append((s, p.get("emotion"), float(p.get("pause", 0.3)) if last else 0.12))
    return out


def chatterbox(text: str, ref: Path, out: Path, budget: float, plan: list | None = None) -> None:
    import numpy as np
    import torch
    from chatterbox.tts import ChatterboxTTS
    torch.set_num_threads(max(1, torch.get_num_threads()))
    started = time.monotonic()
    model = ChatterboxTTS.from_pretrained(device="cpu")
    model.prepare_conditionals(str(ref), exaggeration=0.4)
    pieces = []
    for i, (sent, mood, pause) in enumerate(_lines(text, plan, 260)):
        if time.monotonic() - started > budget:
            raise TimeoutError(f"chatterbox over {budget:.0f}s budget at sentence {i}")
        # owner: Kokoro pace is better -> lower cfg_weight speeds delivery;
        # expressiveness follows the line's mood (0.4 when there is no plan)
        ex = EXAGGERATION.get(mood or "", 0.4)
        import os
        cfg = float(os.environ.get("VOICE_CFG_WEIGHT", "0.3") or 0.3)  # 0.5 = Chatterbox's own pace
        wav = model.generate(sent, exaggeration=ex, cfg_weight=cfg, temperature=0.7)
        pieces += [wav.squeeze(0).cpu().numpy().astype("float32"),
                   np.zeros(int(model.sr * pause), dtype="float32")]
    _write(out, np.concatenate(pieces), model.sr)


def openvoice(base: Path, ref: Path, out: Path) -> None:
    from huggingface_hub import hf_hub_download
    from openvoice.api import OpenVoiceBaseClass, ToneColorConverter

    class _Converter(ToneColorConverter):
        """ToneColorConverter without the wavmark watermark model (its
        __init__ always loads wavmark and takes no switch for it)."""
        def __init__(self, config_path, device="cpu"):
            OpenVoiceBaseClass.__init__(self, config_path, device=device)
            self.watermark_model = None
            self.version = getattr(self.hps, "_version_", "v1")

    cfg = hf_hub_download("myshell-ai/OpenVoiceV2", "converter/config.json")
    ckpt = hf_hub_download("myshell-ai/OpenVoiceV2", "converter/checkpoint.pth")
    conv = _Converter(cfg, device="cpu")
    conv.load_ckpt(ckpt)
    src_se = conv.extract_se([str(base)])
    tgt_se = conv.extract_se([str(ref)])
    tmp = out.with_suffix(".ov.wav")
    conv.convert(audio_src_path=str(base), src_se=src_se, tgt_se=tgt_se,
                 output_path=str(tmp), tau=0.3)
    import soundfile as sf
    data, sr = sf.read(str(tmp))
    _write(out, data, sr)
    tmp.unlink(missing_ok=True)


def _transcribe(path: Path) -> str:
    from faster_whisper import WhisperModel
    m = WhisperModel("small.en", device="cpu", compute_type="int8")
    segs, _ = m.transcribe(str(path), beam_size=1, vad_filter=True)
    return " ".join(s.text.strip() for s in segs).strip()


def _wer(ref: str, hyp: str) -> float:
    r = re.findall(r"[a-z0-9']+", ref.lower()); h = re.findall(r"[a-z0-9']+", hyp.lower())
    if not r:
        return 1.0
    d = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        prev, d[0] = d[0], i
        for j, hw in enumerate(h, 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (rw != hw))
            prev, d[j] = d[j], cur
    return d[len(h)] / len(r)


def indicf5(text: str, ref: Path, out: Path, budget: float, max_wer: float,
            plan: list | None = None, ref_dir: Path | None = None) -> None:
    """IndicF5 (AI4Bharat, MIT, gated on Hugging Face: needs HF_TOKEN with
    access). It needs the reference clip's words, so Whisper writes them.
    IndicF5 was trained on Indian languages, not English, so its English is
    checked: Whisper transcribes the result and a high word error rate fails
    this engine and the next one speaks instead."""
    import numpy as np
    from transformers import AutoModel
    started = time.monotonic()
    ref_text = _transcribe(ref)
    if len(ref_text.split()) < 5:
        raise RuntimeError("could not transcribe the reference clip")
    # Owner's per-mood clips, when recorded: IndicF5 copies the mood of the
    # clip it hears, so each line uses the clip for its mood.
    refs = {None: (ref, ref_text)}

    def _ref_for(mood):
        if mood in refs:
            return refs[mood]
        clip = ref_dir / f"ref_{mood}.wav" if ref_dir and mood else None
        if clip and clip.exists():
            words = _transcribe(clip)
            refs[mood] = (clip, words) if len(words.split()) >= 5 else refs[None]
        else:
            refs[mood] = refs[None]
        return refs[mood]

    model = AutoModel.from_pretrained("ai4bharat/IndicF5", trust_remote_code=True, low_cpu_mem_usage=False)  # newer transformers build models on the "meta" device first, which IndicF5's own code can't run on
    try:  # Kaggle GPU (25 Dec 2026): seconds a sentence there, minutes on GitHub's CPU
        import torch
        if torch.cuda.is_available():
            model = model.to("cuda")
    except Exception as exc:  # noqa: BLE001 - CPU still works
        print(f"indicf5 stays on CPU: {exc}", flush=True)
    pieces = []
    for i, (sent, mood, pause) in enumerate(_lines(text, plan, 200)):
        if time.monotonic() - started > budget:
            raise TimeoutError(f"indicf5 over {budget:.0f}s budget at sentence {i}")
        clip, words = _ref_for(mood)
        a = model(sent, ref_audio_path=str(clip), ref_text=words)
        a = np.asarray(a)
        if a.dtype == np.int16:
            a = a.astype("float32") / 32768.0
        pieces += [a.astype("float32").reshape(-1), np.zeros(int(24000 * pause), dtype="float32")]
    _write(out, np.concatenate(pieces), 24000)
    heard = _transcribe(out)
    wer = _wer(text, heard)
    print(f"indicf5 word error rate {wer:.2f}", flush=True)
    if wer > max_wer:
        out.unlink(missing_ok=True)
        raise RuntimeError(f"indicf5 English unclear (word error rate {wer:.2f} > {max_wer})")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["chatterbox", "openvoice", "indicf5"], required=True)
    ap.add_argument("--ref", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--text-file", type=Path)
    ap.add_argument("--base", type=Path, help="narration to re-colour (openvoice)")
    ap.add_argument("--budget", type=float, default=600.0)
    ap.add_argument("--max-wer", type=float, default=0.25)
    ap.add_argument("--plan", type=Path, help="JSON [{text, emotion, pause}] per line")
    ap.add_argument("--ref-dir", type=Path, help="folder of ref_<mood>.wav clips (indicf5)")
    a = ap.parse_args(argv)
    import json
    plan = json.loads(a.plan.read_text(encoding="utf-8")) if a.plan else None
    if a.mode == "indicf5":
        indicf5(a.text_file.read_text(encoding="utf-8"), a.ref, a.out, a.budget, a.max_wer, plan, a.ref_dir)
    elif a.mode == "chatterbox":
        chatterbox(a.text_file.read_text(encoding="utf-8"), a.ref, a.out, a.budget, plan)
    else:
        openvoice(a.base, a.ref, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
