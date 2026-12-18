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

## Live Instagram model (18 Dec 2026)
`CONTENT_MODEL=google/gemini-3.8-flash` via OpenRouter is the explicit
operator choice for Instagram workflows (paid; raw-id override in
`ModelRouter`, `max_tokens=8192` because reasoning consumes budget before the
JSON answer). Agent timeouts are sized for it (research 120s, strategy/QA
90s). If it fails after retries the gateway falls back to mock only loudly
(`::warning::` + recorded reason in result/archive metadata) and the brief is
rebuilt topic-specifically; mock content must never pass as real-model output.
