# Model & Provider Strategy

## Strict local inference

Production model inference runs only on the local Ollama daemon. The default model is Qwen3 4B (Apache-2.0), loaded on the GitHub Actions runner for each job. No hosted model inference endpoints, proprietary model APIs, or API-key fallbacks are configured.

- ollama — local inference through OLLAMA_BASE_URL (default http://127.0.0.1:11434).
- mock — deterministic test adapter only; never used as a production fallback.

The model router explicitly rejects every provider other than ollama and mock. If local Ollama is unavailable, production inference fails closed instead of silently switching to a hosted service.

## Runtime

Workflows install Ollama, start the local daemon, and pull qwen3:4b before invoking content-generation agents. The model weights are cached between workflow runs when GitHub Actions cache is available. GitHub Actions still supplies the ephemeral compute runner; model inference itself is local to that runner. For a persistent, owner-controlled GPU host, configure a self-hosted GitHub Actions runner and point Ollama to its loopback service.

## Licensing

The configured Qwen3 4B model is distributed under Apache-2.0. Verify model card and license before changing the model tag. The mock adapter is deterministic test-only behavior.
