# Deployment

## Local Development

1. Python 3.11+ required.
2. Install [Ollama](https://ollama.com/download) and start its local service.
3. Pull the production open-weight models: `ollama pull qwen3:1.7b`, `ollama pull qwen2.5:1.5b`, and `ollama pull deepseek-r1:1.5b`.
4. Install dependencies: `pip install -r requirements.txt && pip install -e .`.
5. Install Playwright Chromium: `python -m playwright install chromium`.
6. Set `OLLAMA_BASE_URL=http://127.0.0.1:11434` if using a non-default local endpoint.

Production inference uses Ollama only. No OpenRouter, GitHub Models, Groq, Gemini, or other hosted model API credentials are required.

## GitHub Actions Workflows

- `.github/workflows/ci.yml`: Runs `pytest` on pushes and pull requests.
- `.github/workflows/daily_reels.yml`: Daily 06:00 IST generation, QA, archive, and direct Reel publishing.
- `.github/workflows/daily_carousels.yml`: Daily 13:00 IST generation, QA, archive, and direct Carousel publishing.
- `.github/workflows/daily_deep_reels.yml`: Daily 17:00 IST generation, QA, archive, and direct Reel publishing with a companion PDF archive.
- `.github/workflows/daily_research.yml`: Manual topic research and planning.
- `.github/workflows/content_generation.yml`: Manual preview-only generation.

Each daily workflow restores the Ollama model cache, installs the Ollama runtime on its ephemeral GitHub-hosted Ubuntu runner, starts a loopback-only local service, downloads/verifies the required model weights, and then starts generation. This uses CPU inference on standard hosted runners; first runs or cache misses take longer while weights download. The model cache is an optimization and is not required for correctness.

There is no standalone scheduled-publishing workflow. Each daily production workflow publishes its own approved output immediately after generation.

## Automation Switches

Set repository Actions variable `AUTO_GENERATE=false` to pause the three daily generation workflows. If unset or set to `true`, generation remains enabled.

Set repository Actions variable `AUTO_PUBLISH=false` to keep generating and archiving while blocking all Instagram/Zapier publishing. Set it to `true` only after configuring a publicly reachable `PUBLIC_MEDIA_BASE_URL` and provider credentials. Manual workflow dispatch also requires the explicit `live_publish=true` input.

No R2 or object-storage credentials are required. For direct Meta publishing, configure `PUBLIC_MEDIA_BASE_URL` to an HTTPS origin that already serves the generated media paths. Generation and archiving work without this variable; live publishing remains blocked until public media URLs are available. For Meta, configure secrets `META_IG_USER_ID`, `META_ACCESS_TOKEN`; `META_LOGIN_FLOW` must match the token type. For Zapier, configure `ZAPIER_PUBLISH_WEBHOOK_URL`.

No model-provider API key is needed or read by the production workflows.
