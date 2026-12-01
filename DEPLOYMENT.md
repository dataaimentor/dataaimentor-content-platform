# Deployment

## Local Development

1. Python 3.11+ required.
2. Install dependencies: `pip install -r requirements.txt && pip install -e .`
3. Install Playwright Chromium: `python -m playwright install chromium`
4. Copy `.env.example` to `.env` if testing live free-tier providers (`GITHUB_TOKEN`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or local `OLLAMA_BASE_URL`).

## GitHub Actions Workflows

- `.github/workflows/ci.yml`: Runs `pytest` on pushes and pull requests and remains active while application automation is disabled.
- `.github/workflows/daily_research.yml`: Manual `workflow_dispatch` to generate a 30-day topic plan artifact.
- `.github/workflows/content_generation.yml`: Manual `workflow_dispatch` to run a preview-only content generation job (`AUTO_PUBLISH=false`).

No competing daily production schedules are enabled.

## Global Automation Switch

Set repository Actions variable `AUTO_PUBLISH` to `false` to disable all application workflows (daily generation, carousels, research, manual generation, and scheduled publishing). CI remains active. Set it to `true` only after configuring storage and Meta credentials.

Required R2 Actions secrets: `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`. Required repository variable: `R2_PUBLIC_BASE_URL` (public HTTPS base URL). Meta secrets: `META_IG_USER_ID`, `META_ACCESS_TOKEN`; `META_LOGIN_FLOW` must match the token type.
