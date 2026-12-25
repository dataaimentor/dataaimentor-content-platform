"""Runs ON Kaggle's free GPU (25 Dec 2026). Pushed by gpu/kaggle.py with a job
baked in: his IndicF5 voice for each script, then the art library.
His voice clip comes from his own private Kaggle dataset and the Hugging
Face token from Kaggle's own Secrets; neither is sent by GitHub.

Writes everything to /kaggle/working, which gpu/kaggle.py downloads.
Art model: Stable Diffusion XL base 1.0 (CreativeML Open RAIL++-M: commercial
use allowed within its use rules). No people, no text, no logos, no
look-alikes of real brands or characters.
"""
import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

JOB = json.loads(base64.b64decode("__JOB__").decode())
W = Path("/kaggle/working")
RESULT = {"voice": {}, "art": {}, "started": time.time()}


def sh(cmd):
    print("+", cmd, flush=True)
    return subprocess.run(cmd, shell=True).returncode


def save():
    (W / "result.json").write_text(json.dumps(RESULT, indent=1))


def _hf_token():
    """HF_TOKEN from Kaggle's own Secrets (Add-ons > Secrets on this notebook)."""
    try:
        from kaggle_secrets import UserSecretsClient
        return UserSecretsClient().get_secret("HF_TOKEN") or ""
    except Exception as exc:  # noqa: BLE001
        print("no HF_TOKEN in Kaggle Secrets:", exc, flush=True)
        RESULT["secret_error"] = str(exc)[:300]
        return ""


def _ref_clip():
    """His reference clip from his private Kaggle dataset, never sent by us."""
    clips = [p for p in sorted(Path("/kaggle/input").rglob("*"))
             if p.suffix.lower() in (".wav", ".flac", ".m4a", ".mp3", ".ogg")]
    RESULT["inputs_seen"] = [str(p)[len("/kaggle/input/"):] for p in clips][:10]
    return next((p for p in clips if "ref" in p.name.lower()), clips[0] if clips else None)


def voice():
    v = JOB["voice"]
    tok = _hf_token()
    ref = _ref_clip()
    RESULT["voice_inputs"] = {"hf_token": bool(tok), "ref_clip": ref.name if ref else None}
    if not (tok and ref):
        raise RuntimeError("needs HF_TOKEN in Kaggle Secrets and the voice dataset attached")
    os.environ["HF_TOKEN"] = tok
    os.environ["HUGGING_FACE_HUB_TOKEN"] = tok
    sh('pip install -q "git+https://github.com/ai4bharat/IndicF5.git" faster-whisper soundfile '
       '"transformers<4.50" "pyarrow<18"')
    sh('python -c "import torch;print(\'cuda\', torch.cuda.is_available())"')
    (W / "cli.py").write_bytes(base64.b64decode(v["cli"]))
    out = W / "voice"
    out.mkdir(exist_ok=True)
    for name, text in v["scripts"].items():
        (W / f"{name}.txt").write_text(text)
        t0 = time.time()
        code = sh(f'python {W}/cli.py --mode indicf5 --ref "{ref}" --out {out}/{name}.wav '
                  f'--text-file {W}/{name}.txt --budget 2400 --max-wer {v.get("max_wer", 0.35)}')
        ok = code == 0 and (out / f"{name}.wav").exists()
        RESULT["voice"][name] = {"ok": ok, "seconds": round(time.time() - t0)}
        save()
    (W / "cli.py").unlink(missing_ok=True)


def art():
    a = JOB["art"]
    sh("pip install -q -U diffusers accelerate")
    import torch
    from diffusers import StableDiffusionXLPipeline
    pipe = StableDiffusionXLPipeline.from_pretrained(
        "stabilityai/stable-diffusion-xl-base-1.0", torch_dtype=torch.float16, variant="fp16",
        use_safetensors=True).to("cuda")
    out = W / "art"
    out.mkdir(exist_ok=True)
    for item in a["items"]:
        t0 = time.time()
        try:
            g = torch.Generator("cuda").manual_seed(int(item["seed"]))
            img = pipe(prompt=f"{item['prompt']}, {a['style']}", negative_prompt=a["negative"],
                       width=768, height=1344, num_inference_steps=28, guidance_scale=6.5, generator=g).images[0]
            img.convert("RGB").save(out / f"{item['name']}.jpg", quality=84, optimize=True)
            RESULT["art"][item["name"]] = {"ok": True, "seconds": round(time.time() - t0)}
        except Exception as exc:  # noqa: BLE001
            RESULT["art"][item["name"]] = {"ok": False, "error": str(exc)[:200]}
        save()


for step in JOB.get("steps", []):
    try:
        {"voice": voice, "art": art}[step]()
    except Exception as exc:  # noqa: BLE001
        RESULT[f"{step}_error"] = str(exc)[:500]
        print(step, "failed:", exc, flush=True)
    save()
RESULT["finished"] = time.time()
save()
