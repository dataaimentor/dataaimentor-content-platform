# Roadmap

## Completed (v0.1.0)
- Atomic JSON state manager + JSON Schema validation.
- Task manager with idempotency keys, explicit states, and retry limits.
- Provider-independent inference gateway (`mock`, `github_models`, `groq`, `openrouter`, `ollama`) with cost-control policy.
- Four specialized agents (`ResearchAgent`, `ContentStrategyAgent`, `TechnicalQAAgent`, `ReliabilityAgent`) with graceful degradation.
- Topic discovery, deduplication, central content registry, and 30-day (60-Reel) planner.
- Reel, Carousel, PDF Guide, and Caption generators and renderers.
- Deterministic, factual, media, and AI QA gates.
- Local content-hashed storage, publishing queue (`AUTO_PUBLISH=false`), and analytics analyzer.

## Future Enhancements
- Live provider integration tests triggered manually via `workflow_dispatch`.
- Optional `boto3`-backed Cloudflare R2 uploads in `R2StorageAdapter` when media volume grows.
- Live Instagram Graph API adapter implementation and insights ingestion once explicitly approved.
- Human approval CLI/UI reviewer for `PublishingQueue`.
