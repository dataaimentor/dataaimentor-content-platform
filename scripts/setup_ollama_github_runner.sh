#!/usr/bin/env bash
set -euo pipefail

export OLLAMA_HOST="${OLLAMA_BASE_URL:-http://127.0.0.1:11434}"
export OLLAMA_NUM_PARALLEL=1
export OLLAMA_MAX_LOADED_MODELS=1
export OLLAMA_KEEP_ALIVE=0

if ! command -v ollama >/dev/null 2>&1; then
  curl -fsSL https://ollama.com/install.sh | sh
fi

if ! curl --silent --fail "${OLLAMA_HOST}/api/tags" >/dev/null 2>&1; then
  nohup ollama serve >/tmp/ollama-serve.log 2>&1 &
fi

ready=0
for attempt in $(seq 1 60); do
  if curl --silent --fail "${OLLAMA_HOST}/api/tags" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 2
done
if [ "$ready" -ne 1 ]; then
  echo "::error::Ollama did not become ready on ${OLLAMA_HOST}"
  cat /tmp/ollama-serve.log || true
  exit 1
fi

for model in qwen3:1.7b qwen2.5:1.5b deepseek-r1:1.5b; do
  echo "Ensuring local model is available: $model"
  ollama pull "$model"
done

python - <<'PY'
import json
import os
import urllib.request

base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
with urllib.request.urlopen(f"{base}/api/tags", timeout=15) as response:
    payload = json.load(response)
available = {item.get("name") for item in payload.get("models", [])}
required = {"qwen3:1.7b", "qwen2.5:1.5b", "deepseek-r1:1.5b"}
missing = sorted(required - available)
if missing:
    raise SystemExit(f"Required local Ollama models missing after pull: {missing}")
print("Ollama preflight passed. All required open-weight models are local.")
PY
