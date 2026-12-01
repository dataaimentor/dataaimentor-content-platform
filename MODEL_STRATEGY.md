# Model & Provider Strategy

## Production inference: open-source models only

Every production agent has its own model alias, primary model, dedicated fallback, timeout, and retry policy in `config/agent_config.json`. The four primary models are deliberately distinct; one agent never borrows another agent's alias.

| Agent | Primary model | License | Dedicated fallback |
|---|---|---|---|
| Research & Content Intelligence | Qwen3 235B A22B | Apache-2.0 | DeepSeek V3.1 (MIT) |
| Content Strategy & Planning | Devstral 2 2512 | Apache-2.0 | Mistral Small 3.1 24B (Apache-2.0) |
| Technical QA | GPT-OSS 120B | Apache-2.0 | DeepSeek R1 0528 (MIT) |
| Model Reliability | GPT-OSS 20B | Apache-2.0 | Qwen3 4B (Apache-2.0) |

All configured production model IDs use OpenRouter's `:free` routes and open-source licenses (Apache-2.0 or MIT). No Gemini, GPT-4, Llama Community License, or proprietary hosted model is selected by production aliases. The mock adapter is disabled in production configuration and is enabled only inside isolated unit-test fixtures.

## Provider and credential

The production adapter is OpenAI-compatible OpenRouter:
- Base URL: `https://openrouter.ai/api/v1`
- Required GitHub Actions secret: `OPENROUTER_API_KEY`
- The key is injected only into generation jobs; it is never stored in the repository.

The four agents use separate model IDs and separate model policies while sharing one provider credential. Free-route availability, rate limits, and model routing are controlled by OpenRouter and can change. The free pool has shared usage limits; if a model is unavailable, its own configured fallback is attempted.

## Safety and fallback policy

- `allow_paid_fallback` is `false`; every configured model has `is_paid: false`.
- Every production model is tagged `osi_approved` with an Apache-2.0 or MIT license.
- Fallbacks are agent-specific. A fallback response is marked `NEEDS_REVIEW`; it cannot silently pass the independent QA gate or authorize publishing.
- If inference is unavailable, deterministic fallbacks preserve preview artifacts where safe. Technical QA fallback cannot authorize publication.
- The mock provider is disabled in production and exists only for isolated CI/unit tests.

## Local development

The existing Ollama adapter remains available in code for local experimentation, but it is not a production default and no local endpoint is assumed on GitHub-hosted runners.
