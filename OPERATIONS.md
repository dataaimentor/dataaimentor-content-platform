# Operations & Troubleshooting

## Common Commands

- **Run all tests**: `python -m pytest -v`
- **Check system & model health**: `python scripts/system_health.py`
- **Generate 30-day plan**: `python scripts/research_topics.py --days 30 --save-report`
- **Produce preview assets**: `python scripts/run_pipeline.py --topic "<topic>" --category "<cat>" --formats reel carousel guide`

## Troubleshooting

- **Playwright executable missing**: Run `python -m playwright install chromium`.
- **Offline TTS**: If `local Kokoro ONNX / Piper` cannot reach Microsoft's TTS endpoint, `ReelRenderer` automatically falls back to a synthesized WAV track so video rendering and audio-stream checks still succeed.
- **Provider rate limit / failure**: `InferenceGateway` records the failure in `ModelHealthTracker` (`data/memory/system_memory.json`) and attempts the explicit non-paid fallback configured in `config/model_registry.json`.
