FROM python:3.12-slim
# Open-source only: Chromium via Playwright, PulseAudio, espeak-ng fallback,
# ffmpeg. Kokoro/Piper/Whisper weights are mounted/downloaded free locally.
RUN apt-get update && apt-get install -y --no-install-recommends \
    pulseaudio pulseaudio-utils espeak-ng ffmpeg xvfb curl \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir playwright && playwright install --with-deps chromium
WORKDIR /app
COPY . /app
CMD ["bash", "deploy/office/entrypoint.sh"]
