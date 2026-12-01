# Data AI Mentor Autonomous Content Platform

Centralized, modular, AI-powered content production platform for **Data AI Mentor** (`@dataaimentor`).

## Overview

This repository is an independent content platform designed to research technical topics, plan non-repetitive educational content, generate and render **Instagram Reels (1080×1920 MP4)**, **Instagram Carousels (1080×1350 PNGs)**, and **PDF Field Guides (A4)**, enforce deterministic and AI-assisted quality gates, store content-hashed media assets, and automatically approve only content that passes deterministic, factual, media, and AI QA gates. Publishable media is uploaded to Cloudflare R2. `AUTO_PUBLISH=false` disables all application automation workflows.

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
- [QUALITY_STANDARDS.md](QUALITY_STANDARDS.md) — Deterministic, factual, media, and AI QA gates
- [SECURITY.md](SECURITY.md) — Secrets handling, permissions, and publishing safety
- [DEPLOYMENT.md](DEPLOYMENT.md) — Local and GitHub Actions setup
- [OPERATIONS.md](OPERATIONS.md) — Running, monitoring, and troubleshooting
- [ROADMAP.md](ROADMAP.md) — Future enhancements
- [EXISTING_SYSTEMS.md](EXISTING_SYSTEMS.md) — Read-only inventory of existing Data AI Mentor repositories

## Automation controls

The publishing switch is deliberately separate from content production:

- `AUTO_PUBLISH=false` (default): scheduled generation, rendering, local storage, and archive commits continue. No Instagram or Zapier publication is allowed.
- `AUTO_PUBLISH=true`: publication workflows may publish only content that passed the independent QA gate and has verified public media URLs. Manual live publishing additionally requires `--confirm-live` (and the manual workflow's explicit live confirmation).
- `AUTO_GENERATE=false`: optional emergency pause for scheduled generation workflows. If this repository variable is unset or set to `true`, generation remains enabled.

Daily generated media is force-added to the Git archive despite the local binary-file ignore rules. If R2 is unavailable, generated files remain archived locally, but social content is not inserted into the publishable queue and guide PDFs are not advertised as downloadable lead magnets.

Mock QA results are not publish authorization. Drafts can still be generated and archived with `qa_blocked` metadata; only independently reviewed, QA-approved items may enter the publishing queue.
