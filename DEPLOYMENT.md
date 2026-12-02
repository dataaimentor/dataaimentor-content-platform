# Deployment

## Local Development

1. Python 3.11+ required.
2. Install dependencies: `pip install -r requirements.txt && pip install -e .`
3. Install Playwright Chromium: `python -m playwright install chromium`
4. Copy `.env.example` to `.env` if testing live free-tier providers (`GITHUB_TOKEN`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or local `OLLAMA_BASE_URL`).

## GitHub Actions Workflows

- `.github/workflows/ci.yml`: Runs `pytest` on every push and pull request to `main` with `AUTO_PUBLISH=false`.
- `.github/workflows/daily_research.yml`: Manual `workflow_dispatch` to generate a 30-day topic plan artifact.
- `.github/workflows/content_generation.yml`: Manual `workflow_dispatch` to run a preview-only content generation job (`AUTO_PUBLISH=false`).

No competing daily production schedules are enabled.
