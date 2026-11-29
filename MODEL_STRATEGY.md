# Model & Provider Strategy

## Provider-Independent Gateway

`InferenceGateway` decouples all agents from specific LLM providers via `ModelRouter` and `BaseProviderAdapter`:

- `mock` (`MockProviderAdapter`) — Default for offline development and CI.
- `github_models` (`OpenAICompatibleAdapter`) — Free-tier GitHub Models via `GITHUB_TOKEN`.
- `groq` (`OpenAICompatibleAdapter`) — Free-tier Groq via `GROQ_API_KEY`.
- `openrouter` (`OpenAICompatibleAdapter`) — Free-tier `:free` OpenRouter models via `OPENROUTER_API_KEY`.
- `ollama` (`OllamaAdapter`) — Local models via `OLLAMA_BASE_URL` (default `http://localhost:11434`).

## Licensing Classification

`config/model_registry.json` explicitly separates models by `license_category`:
- `osi_approved` (e.g., MIT, Apache-2.0)
- `open_weight` (e.g., Llama Community License)
- `proprietary` (e.g., GitHub Models hosted proprietary endpoints)

## Cost Control

- `allow_paid_fallback` is `false` by default; `ModelRouter.resolve()` raises `ModelPolicyError` if a paid model is requested while disabled.
- Fallbacks are explicit per model in `config/model_registry.json` and never silently switch to paid APIs.
