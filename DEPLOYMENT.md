# Deployment

## Local Development
1. Python 3.11+ required.
2. Install Ollama and start its local service.
3. Pull `qwen3:1.7b`, `qwen2.5:1.5b`, and `deepseek-r1:1.5b`.
4. Install dependencies: `pip install -r requirements.txt && pip install -e .`.
5. Install Chromium: `python -m playwright install chromium`.
6. Set `OLLAMA_BASE_URL` if using a non-default endpoint.

Production inference uses local Ollama; no hosted model API key is required.

## GitHub Actions
Daily workflows generate, QA, archive, and publish only when the safety gates permit. GitHub-hosted runners use CPU inference and cache model weights where possible.

## Automation Switches
Set `AUTO_GENERATE=false` to pause generation. Set `AUTO_PUBLISH=false` to keep generating and archiving while blocking Instagram/Zapier publishing. Set it to `true` only after configuring provider credentials and, for direct Meta publishing, `PUBLIC_MEDIA_BASE_URL` to a public HTTPS origin that serves the generated media paths. Manual runs also require `live_publish=true`.

No R2 or object-storage credentials are required. Configure `META_IG_USER_ID` and `META_ACCESS_TOKEN` for Meta, or `ZAPIER_PUBLISH_WEBHOOK_URL` for Zapier.
