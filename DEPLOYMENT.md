# Deployment

## Local Development

1. Python 3.11+ required.
2. Install dependencies: `pip install -r requirements.txt && pip install -e .`
3. Install Playwright Chromium for content rendering: `python -m playwright install chromium`
4. Copy `.env.example` to `.env` if testing supported inference providers (`GITHUB_TOKEN`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or local `OLLAMA_BASE_URL`).

## Agent Command Center

Start the dashboard locally:

```bash
uvicorn content_platform.dashboard.app:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000`. The dashboard API is served by the same process. Agent runs create persistent task and event records. The configured provider is visible in each agent's card; mock inference and deterministic fallback are explicitly surfaced by the execution result.

The dashboard binds to localhost by default. Do not expose it publicly without adding authentication, TLS, rate limits and an explicit deployment/security review. It does not provide a route to enable publishing or bypass the existing publishing safety checks. Specialist workers use the configured `default_reasoning` alias unless `AGENT_COMMAND_CENTER_MODEL_ALIAS` is set; for local Qwen inference, set it to `ollama-qwen2.5-7b` after pulling `qwen2.5:7b` and starting Ollama. The dashboard exposes the resolved provider/model so mock mode is distinguishable from live Ollama inference.

## GitHub Actions Workflows

- `.github/workflows/ci.yml`: Runs `pytest` on every push and pull request to `main` with `AUTO_PUBLISH=false`.
- `.github/workflows/daily_research.yml`: Manual `workflow_dispatch` to generate a 30-day topic plan artifact.
- `.github/workflows/content_generation.yml`: Manual `workflow_dispatch` to run a preview-only content generation job.

No new scheduled publishing workflow is introduced by the dashboard.
