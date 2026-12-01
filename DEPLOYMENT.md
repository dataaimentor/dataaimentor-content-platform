# Deployment

## Local Development

1. Python 3.11+ required.
2. Install dependencies: `pip install -r requirements.txt && pip install -e .`
3. Install Playwright Chromium: `python -m playwright install chromium`
4. Copy `.env.example` to `.env` if testing live free-tier providers (`GITHUB_TOKEN`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or local `OLLAMA_BASE_URL`).

## GitHub Actions Workflows

- `.github/workflows/ci.yml`: Runs `pytest` on pushes and pull requests.
- `.github/workflows/daily_reels.yml`: Daily 06:00 IST generation, QA, archive, and direct Reel publishing.
- `.github/workflows/daily_carousels.yml`: Daily 13:00 IST generation, QA, archive, and direct Carousel publishing.
- `.github/workflows/daily_deep_reels.yml`: Daily 17:00 IST generation, QA, archive, and direct Reel publishing with a companion PDF archive.
- `.github/workflows/daily_research.yml`: Manual topic research and planning.
- `.github/workflows/content_generation.yml`: Manual preview-only generation.

There is no standalone scheduled-publishing workflow. Each daily production workflow publishes its own approved output immediately after generation.

## Automation Switches

Set repository Actions variable `AUTO_GENERATE=false` to pause the three daily generation workflows. If unset or set to `true`, generation remains enabled.

Set repository Actions variable `AUTO_PUBLISH=false` to keep generating and archiving while blocking all Instagram/Zapier publishing. Set it to `true` only after configuring R2 and provider credentials. Manual workflow dispatch also requires the explicit `live_publish=true` input.

Required R2 Actions secrets: `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`. Required repository variable: `R2_PUBLIC_BASE_URL` (public HTTPS base URL). For Meta, configure secrets `META_IG_USER_ID`, `META_ACCESS_TOKEN`; `META_LOGIN_FLOW` must match the token type. For Zapier, configure `ZAPIER_PUBLISH_WEBHOOK_URL`.
