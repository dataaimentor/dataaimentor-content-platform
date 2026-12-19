"""Hugging Face open media models: Kokoro voice + FLUX image (opt-in).

Stdlib only. Auth is ``HF_TOKEN`` from the environment (secret name only;
the value is never logged). Billing is Hugging Face Inference Providers
credits (pay-as-you-go / included monthly credits), not unlimited free --
callers treat failure as warn-not-block and fall back (edge-tts for voice).

Voice is wired into ``ReelRenderer`` TTS. Image generation is deliberately
opt-in only: reel heroes stay real visuals/receipts (AGENTS.md 1.3), so
nothing calls :func:`generate_image` automatically.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from content_platform.models.provider_adapters import AuthenticationError, ProviderError

ROUTER_BASE = "https://router.huggingface.co"
DEFAULT_TTS_MODEL = "hexgrad/Kokoro-82M"          # Apache-2.0
DEFAULT_TTS_VOICE = "af_heart"
DEFAULT_IMAGE_MODEL = "black-forest-labs/FLUX.1-schnell"  # Apache-2.0


def _token() -> str:
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        raise AuthenticationError(
            "HF_TOKEN is missing/empty; Hugging Face media models cannot be "
            "called. Add the HF_TOKEN repo secret and pass it in workflow "
            "env (see HUGGINGFACE.md)")
    return token


def _post(url: str, payload: dict, timeout_seconds: int) -> tuple[bytes, str]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {_token()}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            return resp.read(), resp.headers.get_content_type()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:  # noqa: BLE001 - detail is best effort
            pass
        if exc.code in (401, 403):
            raise AuthenticationError(
                f"Hugging Face authentication failed (HTTP {exc.code}); "
                "check HF_TOKEN has Inference Providers permission") from exc
        raise ProviderError(
            f"Hugging Face HTTP error {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ProviderError(f"Hugging Face network/timeout error: {exc}") from exc


def synthesize_speech(text: str, output_path: Path,
                      timeout_seconds: int = 30) -> Path:
    """English voiceover via Kokoro-82M on the HF router (OpenAI speech API).

    Model/voice overrides: ``HF_TTS_MODEL`` / ``HF_TTS_VOICE`` env vars, so
    any open TTS model served by Inference Providers can be swapped in
    without a code change.
    """
    model = os.environ.get("HF_TTS_MODEL", DEFAULT_TTS_MODEL).strip() or DEFAULT_TTS_MODEL
    voice = os.environ.get("HF_TTS_VOICE", DEFAULT_TTS_VOICE).strip() or DEFAULT_TTS_VOICE
    audio, content_type = _post(
        f"{ROUTER_BASE}/v1/audio/speech",
        {"model": model, "input": text, "voice": voice,
         "response_format": "mp3"},
        timeout_seconds)
    if len(audio) <= 1000 or "json" in content_type:
        raise ProviderError(
            f"Hugging Face TTS returned no usable audio "
            f"({len(audio)} bytes, {content_type}): {audio[:200]!r}")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(audio)
    return output_path


def generate_image(prompt: str, output_path: Path,
                   timeout_seconds: int = 60) -> Path:
    """Opt-in FLUX.1-schnell image via the HF inference router.

    Never called automatically for reel heroes (real visuals rule); use for
    explicitly requested cover/background art only. ``HF_IMAGE_MODEL``
    overrides the model.
    """
    model = os.environ.get("HF_IMAGE_MODEL", DEFAULT_IMAGE_MODEL).strip() or DEFAULT_IMAGE_MODEL
    image, content_type = _post(
        f"{ROUTER_BASE}/hf-inference/models/{model}",
        {"inputs": prompt},
        timeout_seconds)
    if len(image) <= 1000 or not content_type.startswith("image/"):
        raise ProviderError(
            f"Hugging Face image model returned no usable image "
            f"({len(image)} bytes, {content_type}): {image[:200]!r}")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(image)
    return output_path
