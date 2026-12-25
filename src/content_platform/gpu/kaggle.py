"""Send a job to Kaggle's free GPU and bring the results back (25 Dec 2026).

Needs the KAGGLE_USERNAME and KAGGLE_KEY secrets. The job runs as a private
script in his own Kaggle account, with GPU and internet on. His voice clip and
the Hugging Face token travel inside that private script, because Kaggle's own
secrets can only be attached in its web page; the clip is deleted when the job
ends.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SLUG = "dataaimentor-gpu"


def ready() -> bool:
    return bool(os.environ.get("KAGGLE_USERNAME") and os.environ.get("KAGGLE_KEY"))


_AUTH: dict = {}


def _env(new_style: bool) -> dict:
    env = dict(os.environ)
    if new_style:  # Kaggle's newer API tokens: the CLI reads KAGGLE_API_TOKEN
        env["KAGGLE_API_TOKEN"] = os.environ.get("KAGGLE_KEY", "")
    else:
        env.pop("KAGGLE_API_TOKEN", None)
    return env


def _kaggle(*args: str, check: bool = True) -> str:
    tries = [_AUTH["new"]] if "new" in _AUTH else [True, False]
    for new_style in tries:
        r = subprocess.run(["kaggle", *args], capture_output=True, text=True, env=_env(new_style))
        text = (r.stdout or "") + (r.stderr or "")
        if "kaggle auth login" in text or "401" in text or "Unauthorized" in text:
            continue
        _AUTH["new"] = new_style
        break
    if check and r.returncode != 0:
        raise RuntimeError(f"kaggle {' '.join(args[:2])} failed: {(r.stderr or r.stdout)[-1200:]}")
    return (r.stdout or "") + (r.stderr or "")


def _flac(wav_b64: str, work: Path) -> str:
    """His reference clip as small 16 kHz FLAC so the private script stays small."""
    from content_platform.utils.ffmpeg_bin import ffmpeg
    src, dst = work / "ref_in", work / "ref.flac"
    src.write_bytes(base64.b64decode(wav_b64))
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "16000", str(dst)],
                   check=True)
    data = base64.b64encode(dst.read_bytes()).decode()
    src.unlink(missing_ok=True)
    dst.unlink(missing_ok=True)
    return data


def build_job(scripts: dict[str, str] | None, art: dict | None, work: Path) -> dict:
    job: dict = {"steps": []}
    if scripts:
        ref = os.environ.get("VOICE_REF_B64", "")
        if not ref:
            raise RuntimeError("VOICE_REF_B64 secret missing")
        cli = (HERE.parent / "renderers" / "voice_clone_cli.py").read_bytes()
        job["voice"] = {"scripts": scripts, "ref": _flac(ref, work), "cli": base64.b64encode(cli).decode(),
                        "max_wer": float(os.environ.get("VOICE_MAX_WER", "0.35"))}
        job["hf"] = os.environ.get("HF_TOKEN", "")
        job["steps"].append("voice")
    if art:
        job["art"] = art
        job["steps"].append("art")
    return job


def run(job: dict, out: Path, work: Path, timeout_s: int = 3000) -> dict:
    """Push the job, wait for it, download /kaggle/working into out."""
    user = os.environ["KAGGLE_USERNAME"]
    kdir = work / "kernel"
    kdir.mkdir(parents=True, exist_ok=True)
    src = (HERE / "kaggle_kernel.py").read_text(encoding="utf-8")
    payload = base64.b64encode(json.dumps(job).encode()).decode()
    (kdir / "main.py").write_text(src.replace("__JOB__", payload), encoding="utf-8")
    (kdir / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{user}/{SLUG}", "title": SLUG, "code_file": "main.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "dataset_sources": [], "competition_sources": [], "kernel_sources": []}))
    print(_kaggle("kernels", "push", "-p", str(kdir)), flush=True)
    (kdir / "main.py").unlink(missing_ok=True)  # the clip and token leave this machine's disk
    started, status = time.monotonic(), "queued"
    time.sleep(30)
    while time.monotonic() - started < timeout_s:
        msg = _kaggle("kernels", "status", f"{user}/{SLUG}", check=False)
        m = re.search(r'status "?([A-Za-z.]+)"?', msg)
        status = (m.group(1) if m else msg.strip()[-40:]).lower().replace("kernelworkerstatus.", "")
        print(f"kaggle: {status} after {round(time.monotonic() - started)} s", flush=True)
        if status in ("complete", "error", "cancelacknowledged", "cancelrequested"):
            break
        time.sleep(30)
    out.mkdir(parents=True, exist_ok=True)
    _kaggle("kernels", "output", f"{user}/{SLUG}", "-p", str(out), check=False)
    res = out / "result.json"
    result = json.loads(res.read_text()) if res.exists() else {}
    result["kaggle_status"] = status
    log = next(out.glob("*.log"), None)
    if log and status != "complete":
        result["log_tail"] = log.read_text(errors="replace")[-3000:]
    return result
