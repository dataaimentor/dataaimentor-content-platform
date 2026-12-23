# Build from repo root: docker compose -f deploy/office/docker-compose.yml build
FROM python:3.12-slim
# Open-source only: Chromium via Playwright, PulseAudio, espeak-ng fallback,
# ffmpeg, kokoro-onnx TTS. Kokoro/Piper/Whisper weights mounted at /app/models
# (free local weights; never HF Inference API credits).
RUN apt-get update && apt-get install -y --no-install-recommends \
    pulseaudio pulseaudio-utils espeak-ng ffmpeg xvfb curl \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir playwright kokoro-onnx \
    && playwright install --with-deps chromium
WORKDIR /app
ENV PYTHONPATH=/app/src
COPY src ./src
COPY scripts ./scripts
COPY dashboard ./dashboard
COPY config ./config
COPY deploy ./deploy
CMD ["bash", "deploy/office/entrypoint.sh"]
