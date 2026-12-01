# Data AI Mentor Autonomous Content Platform

Centralized, modular, AI-powered content production platform for **Data AI Mentor** (`@dataaimentor`).

## Overview

This repository researches technical topics, plans non-repetitive educational content, generates and renders **Instagram Reels (1080×1920 MP4)**, **Instagram Carousels (1080×1350 PNGs)**, and **PDF Field Guides (A4)**, enforces deterministic and AI-assisted quality gates, stores content-hashed media assets, and uploads publishable media to Cloudflare R2.

Each daily production workflow owns its complete lifecycle: generate → QA → archive → publish its own approved Reel or Carousel directly to Instagram. The deep explainer workflow publishes its Reel and archives the companion PDF. There is no separate scheduled-publishing workflow.

## Production model setup

The four agents use separate Apache-2.0/MIT open-source models through OpenRouter's free routes. Before running a production workflow, add a GitHub Actions repository secret named `OPENROUTER_API_KEY`. Without this secret, the agents fall back to deterministic preview behavior and the QA gate blocks publishing. No paid model fallback is configured.

See [MODEL_STRATEGY.md](MODEL_STRATEGY.md) for the per-agent model map and fallback policy.

## Quick Start

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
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

### Run the End-to-End Pipeline (Preview Only)

```bash
python scripts/run_pipeline.py --topic "Python Generators vs Lists for Streaming ETL" --category "Python" --pillar "Data Engineering" --formats reel carousel guide
```

### Check System Health

```bash
python scripts/system_health.py
```

## Daily GitHub Actions

| Workflow | IST schedule | What it does |
|---|---:|---|
| Daily Standard Reels | 06:00 | Generate, QA, archive final MP4, publish approved Reel |
| Daily Carousels | 13:00 | Generate, QA, archive final PNG slides, publish approved Carousel |
| Daily Deep Explainer Reels & PDF | 17:00 | Generate, QA, archive final MP4 and PDF, publish approved Reel |
| CI | On pushes and pull requests | Run the test suite |

The three daily workflows can also be run manually. Manual publishing requires setting the workflow input `live_publish=true`; scheduled publishing uses the repository variable `AUTO_PUBLISH=true`.

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture and state model
- [AGENTS.md](AGENTS.md) — Agent responsibilities, schemas, and graceful degradation
- [MODEL_STRATEGY.md](MODEL_STRATEGY.md) — Provider-independent gateway, licensing, and cost control
- [CONTENT_PIPELINE.md](CONTENT_PIPELINE.md) — End-to-end content lifecycle
- [PUBLISHING.md](PUBLISHING.md) — Meta Graph API, Zapier fallback, and direct workflow publishing
- [QUALITY_STANDARDS.md](QUALITY_STANDARDS.md) — Deterministic, factual, media, and AI QA gates
- [SECURITY.md](SECURITY.md) — Secrets handling, permissions, and publishing safety
- [DEPLOYMENT.md](DEPLOYMENT.md) — Local and GitHub Actions setup
- [OPERATIONS.md](OPERATIONS.md) — Running, monitoring, and troubleshooting
- [ROADMAP.md](ROADMAP.md) — Future enhancements
- [EXISTING_SYSTEMS.md](EXISTING_SYSTEMS.md) — Read-only inventory of existing Data AI Mentor repositories

## Automation controls

- `AUTO_GENERATE=false`: pause the three scheduled generation workflows. If unset or set to `true`, generation remains enabled.
- `AUTO_PUBLISH=false` (default): generation, QA, R2 upload, and archiving continue, but no Instagram or Zapier publication is allowed.
- `AUTO_PUBLISH=true`: each daily workflow may publish only its own content after the independent QA gate passes and public media URLs are verified. Manual workflow dispatch additionally requires `live_publish=true`.

The global publishing kill switch is checked at the publishing entry point as well as in GitHub Actions. Mock QA results cannot authorize publication. Content that fails QA or lacks verified public media URLs remains archived and is not published.

Archive item folders retain only the final deliverables: `video.mp4` for Reels, `slide_*.png` for Carousels, and `guide.pdf` for PDF guides. The archive index remains available for topic deduplication and cataloguing.
