"""Send a job to Kaggle's free GPU and bring the results back (25 Dec 2026).

Needs the KAGGLE_USERNAME and KAGGLE_KEY secrets. The job runs as a private
script in his own Kaggle account, with GPU and internet on. For his voice, he
keeps the reference clip in his own private Kaggle dataset (KAGGLE_VOICE_DATASET,
default dataaimentor-voice-ref) and HF_TOKEN in the notebook's Kaggle Secrets.
GitHub sends neither, only the scripts to read.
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


def build_job(scripts: dict[str, str] | None, art: dict | None, work: Path | None = None) -> dict:
    job: dict = {"steps": []}
    if scripts:
        cli = (HERE.parent / "renderers" / "voice_clone_cli.py").read_bytes()
        job["voice"] = {"scripts": scripts, "cli": base64.b64encode(cli).decode(),
                        "max_wer": float(os.environ.get("VOICE_MAX_WER", "0.35"))}
        job["steps"].append("voice")
    if art:
        job["art"] = art
        job["steps"].append("art")
    return job


def voice_dataset(user: str) -> str:
    """His private voice dataset: the named one if it exists, else the first
    of his own datasets with "voice" in its name (Kaggle may change a slug)."""
    want = f"{user}/{os.environ.get('KAGGLE_VOICE_DATASET', 'dataaimentor-voice-ref')}"
    listing = _kaggle("datasets", "list", "--mine", "--csv", "-s", "voice", check=False)
    refs = [ln.split(",", 1)[0].strip() for ln in listing.splitlines()[1:] if "/" in ln.split(",", 1)[0]]
    print("his datasets with 'voice':", refs, flush=True)
    return want if want in refs or not refs else refs[0]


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
        "dataset_sources": ([f"{user}/{os.environ.get('KAGGLE_VOICE_DATASET', 'dataaimentor-voice-ref')}"]
                            if "voice" in job.get("steps", []) else []),
        "competition_sources": [], "kernel_sources": []}))
    if "voice" in job.get("steps", []):
        meta = json.loads((kdir / "kernel-metadata.json").read_text())
        meta["dataset_sources"] = [voice_dataset(user)]
        (kdir / "kernel-metadata.json").write_text(json.dumps(meta))
        print("voice dataset:", meta["dataset_sources"][0], flush=True)
    print(_kaggle("kernels", "push", "-p", str(kdir)), flush=True)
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
