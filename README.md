# Data AI Mentor Autonomous Content Platform

Centralized, modular, AI-powered content production platform for **Data AI Mentor** (`@dataaimentor`).

## Overview

This repository is an independent content platform designed to research technical topics, plan non-repetitive educational content, generate and render **Instagram Reels (1080×1920 MP4)**, **Instagram Carousels (1080×1350 PNGs)**, and **PDF Field Guides (A4)**, enforce deterministic and AI-assisted quality gates, store content-hashed media assets, and prepare publication packages for the scheduled publishing workflows (see `PUBLISHING.md`; manual generation stays preview-only with `AUTO_PUBLISH=false`). The generated Reel MP4 can also be uploaded to YouTube through a separate, manually approved GitHub Actions workflow.

## Quick Start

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

### Generate a 30-Day (30-Reel) Content Plan

```bash
python scripts/research_topics.py --days 30 --daily-reels 1 --save-report
```

### Run the End-to-End Pipeline (Mock Models, Preview Only)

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
- [YOUTUBE_PUBLISHING.md](YOUTUBE_PUBLISHING.md) — YouTube OAuth setup and manual cross-publishing workflow
- [QUALITY_STANDARDS.md](QUALITY_STANDARDS.md) — Deterministic, factual, media, and AI QA gates
- [SECURITY.md](SECURITY.md) — Secrets handling, permissions, and publishing safety
- [DEPLOYMENT.md](DEPLOYMENT.md) — Local and GitHub Actions setup
- [OPERATIONS.md](OPERATIONS.md) — Running, monitoring, and troubleshooting
- [ANALYTICS_EXPERIMENT.md](ANALYTICS_EXPERIMENT.md) — Instagram baseline, conversion targets, and the 14-day test
- [ROADMAP.md](ROADMAP.md) — Future enhancements
- [EXISTING_SYSTEMS.md](EXISTING_SYSTEMS.md) — Read-only inventory of existing Data AI Mentor repositories
