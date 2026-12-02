# Data AI Mentor Autonomous Content Platform

Centralized, modular, AI-powered content production platform for **Data AI Mentor** (`@dataaimentor`).

## Overview
Researches technical topics, plans educational content, generates and renders Instagram Reels (1080×1920 MP4), Carousels (1080×1350 PNG), and PDF Field Guides (A4), enforces deterministic and AI-assisted quality gates, and stores content-hashed media locally. Public media hosting is optional and vendor-neutral; Cloudflare R2 is not part of the architecture.

Each daily workflow owns its lifecycle: generate → QA → archive → publish its own approved content when publishing is enabled and all required public media/provider conditions are met.

## Production models
Four production agents run open-weight models locally through Ollama. No hosted inference API key is required.

## Quick Start
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
python -m playwright install chromium
python -m pytest -v
```

## Daily GitHub Actions
- Daily Standard Reels — 06:00 IST
- Daily Carousels — 13:00 IST
- Daily Deep Explainer Reels & PDF — 17:00 IST

## Automation controls
- `AUTO_GENERATE=false`: pause scheduled generation.
- `AUTO_PUBLISH=false` (default): generation, QA, local storage, and archiving continue; all publishing is blocked.
- `AUTO_PUBLISH=true`: publishing is attempted only for QA-approved items with public media URLs and valid provider configuration. Direct Meta publishing requires a configured `PUBLIC_MEDIA_BASE_URL` that actually serves the media paths. The platform itself does not provide hosting.

Mock QA cannot authorize publishing. Failed QA or missing public media URLs remain archived and are not published.
