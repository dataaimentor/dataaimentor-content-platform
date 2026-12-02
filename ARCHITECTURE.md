# System Architecture

## Design Principles

1. **Simplicity First**: Single modular Python package (`src/content_platform/`), no external databases (PostgreSQL/Redis/Kafka/Kubernetes omitted intentionally).
2. **Atomic JSON State**: Persistent state is stored in structured JSON files under `data/` using temporary-file + `os.replace()` atomic writes (`StateManager`) and validated against JSON Schemas in `schemas/`.
3. **Deterministic Execution**: File I/O, rendering, media probing, schema validation, deduplication, and publishing safety are deterministic Python code.
4. **Optional AI Layer**: All four agents inherit `BaseAgent`, support `enabled: false` in `config/agent_config.json`, and provide deterministic fallbacks so the platform functions even when model providers are unavailable.

## Directory Layout

- `config/` — Platform settings, agent configs, model registry, content strategy, and quality rules.
- `schemas/` — JSON Schema (Draft 2020-12) contracts for content items, research briefs, tasks, reels, carousels, and guides.
- `data/` — Persistent JSON state (`registry/`, `tasks/`, `memory/`).
- `src/content_platform/core/` — `StateManager`, `TaskManager`, `EventManager`, `Orchestrator`, `ContentPipeline`.
- `src/content_platform/agents/` — `ResearchAgent`, `ContentStrategyAgent`, `TechnicalQAAgent`, `ReliabilityAgent`.
- `src/content_platform/intelligence/` — `TopicDiscovery`, `TopicDeduplicator`, `ContentRegistry`, `ContentPlanner`, `AnalyticsAnalyzer`.
- `src/content_platform/models/` — `InferenceGateway`, `ModelRouter`, `ModelHealthTracker`, and provider adapters (`mock`, `github_models`, `groq`, `openrouter`, `ollama`).
- `src/content_platform/generators/` — Spec generators for Reels, Carousels, Guides, and Captions.
- `src/content_platform/renderers/` — `ReelRenderer` (Playwright + Edge TTS + FFmpeg), `CarouselRenderer` (Pillow), `PDFRenderer` (Playwright Chromium).
- `src/content_platform/quality/` — Deterministic code/structure checks, factual claim checks, media checks, and `QualityGate`.
- `src/content_platform/storage/` — `LocalStorage` (SHA-256 content-addressed) and vendor-neutral `MediaURLResolver`; no cloud storage SDK is required.
- `src/content_platform/publishing/` — `PublishingQueue`, `PublishingSafety`, and `InstagramAdapter` (`AUTO_PUBLISH=false`).
