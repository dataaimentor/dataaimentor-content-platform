# System Architecture

## Design Principles
1. Single modular Python package; no external databases or object-storage service required.
2. Atomic JSON state under `data/`.
3. Deterministic file I/O, rendering, media checks, schema validation, deduplication, and publishing safety.
4. Optional AI agents with deterministic fallbacks.

## Components
- `config/`: platform and agent configuration.
- `schemas/`: JSON contracts.
- `data/`: persistent registry, tasks, and memory.
- `src/content_platform/core/`: state, task, event, orchestration, and pipeline.
- `agents/`, `intelligence/`, `models/`: research, strategy, QA, reliability, discovery, routing, and inference.
- `generators/`, `renderers/`, `quality/`: content generation, rendering, and QA gates.
- `storage/`: SHA-256 content-addressed `LocalStorage` and vendor-neutral `MediaURLResolver`. No cloud storage SDK is required.
- `publishing/`: queue, safety, Meta/Zapier adapters, and publication history.
