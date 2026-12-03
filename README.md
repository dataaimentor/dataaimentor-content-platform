# Data AI Mentor Autonomous Content Platform

Centralized, modular, AI-powered content production platform for **Data AI Mentor** (`@dataaimentor`).

## Agent Command Center

The platform includes a browser-based operations dashboard backed by the existing task manager, event store, inference gateway and agent orchestrator.

### Start the dashboard

```bash
pip install -r requirements.txt
pip install -e .
uvicorn content_platform.dashboard.app:app --host 127.0.0.1 --port 8000 --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

The dashboard provides:
- 30 registered agent workers across Research, Strategy, Creation, Distribution, Community and Analytics.
- Agent directory with per-agent execution and editable JSON task payloads.
- Visual team/workflow canvas.
- Persistent task history, statuses, retries and event stream.
- Live overview refreshed from the backend every 15 seconds.
- API endpoints under `/api/health`, `/api/overview`, `/api/agents`, `/api/tasks`, `/api/events` and `POST /api/agents/{agent_name}/run`.

Specialist agents use the shared provider-independent inference gateway and deterministic fallback behavior. The active model provider is controlled by `config/model_registry.json`; the dashboard does not pretend that a mock provider is a live external LLM. Specialist workers can be switched to a local Ollama model without changing the existing core pipeline aliases by setting `AGENT_COMMAND_CENTER_MODEL_ALIAS=ollama-qwen2.5-7b` before starting the server. Ollama must be installed, the `qwen2.5:7b` model pulled, and the local service running. Without that override, the repository's current `default_reasoning` alias remains in effect. Existing publishing safety checks remain authoritative and agent execution does not bypass them.

## Existing Content Platform

This repository is designed to research technical topics, plan non-repetitive educational content, generate and render **Instagram Reels (1080×1920 MP4)**, **Instagram Carousels (1080×1350 PNGs)**, and **PDF Field Guides (A4)**, enforce deterministic and AI-assisted quality gates, store content-hashed media assets, and prepare publication packages.

### Quick Start

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
pip install -e .
python -m playwright install chromium
```

### Run Tests

```bash
python -m pytest -v
```

### Generate a 30-Day (60-Reel) Content Plan

```bash
python scripts/research_topics.py --days 30 --daily-reels 2 --save-report
```

### Run the End-to-End Pipeline (Preview)

```bash
python scripts/run_pipeline.py --topic "Python Generators vs Lists for Streaming ETL" --category "Python" --pillar "Data Engineering" --formats reel carousel guide
```

### Check System Health

```bash
python scripts/system_health.py
```

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture and state model
- [AGENTS.md](AGENTS.md) — Agent responsibilities, schemas, and graceful degradation
- [MODEL_STRATEGY.md](MODEL_STRATEGY.md) — Provider-independent gateway, licensing, and cost control
- [CONTENT_PIPELINE.md](CONTENT_PIPELINE.md) — End-to-end content lifecycle
- [PUBLISHING.md](PUBLISHING.md) — Meta Graph API, Zapier fallback, and IST scheduling setup
- [QUALITY_STANDARDS.md](QUALITY_STANDARDS.md) — Deterministic, factual, media and AI QA gates
- [SECURITY.md](SECURITY.md) — Secrets handling, permissions and publishing safety
- [DEPLOYMENT.md](DEPLOYMENT.md) — Local and GitHub Actions setup
- [OPERATIONS.md](OPERATIONS.md) — Running, monitoring and troubleshooting
- [ROADMAP.md](ROADMAP.md) — Future enhancements
- [EXISTING_SYSTEMS.md](EXISTING_SYSTEMS.md) — Read-only inventory of existing Data AI Mentor repositories
