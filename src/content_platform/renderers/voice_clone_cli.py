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


def chatterbox(text: str, ref: Path, out: Path, budget: float) -> None:
    import numpy as np
    import torch
    from chatterbox.tts import ChatterboxTTS
    torch.set_num_threads(max(1, torch.get_num_threads()))
    started = time.monotonic()
    model = ChatterboxTTS.from_pretrained(device="cpu")
    model.prepare_conditionals(str(ref), exaggeration=0.45)
    pieces = []
    gap = np.zeros(int(model.sr * 0.12), dtype="float32")
    for i, sent in enumerate(_sentences(text)):
        if time.monotonic() - started > budget:
            raise TimeoutError(f"chatterbox over {budget:.0f}s budget at sentence {i}")
        wav = model.generate(sent, exaggeration=0.45, cfg_weight=0.5, temperature=0.7)
        pieces += [wav.squeeze(0).cpu().numpy().astype("float32"), gap]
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["chatterbox", "openvoice"], required=True)
    ap.add_argument("--ref", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--text-file", type=Path)
    ap.add_argument("--base", type=Path, help="narration to re-colour (openvoice)")
    ap.add_argument("--budget", type=float, default=600.0)
    a = ap.parse_args(argv)
    if a.mode == "chatterbox":
        chatterbox(a.text_file.read_text(encoding="utf-8"), a.ref, a.out, a.budget)
    else:
        openvoice(a.base, a.ref, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
