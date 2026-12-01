# Roadmap

## Completed (v0.1.0)
- Atomic JSON state manager + JSON Schema validation.
- Task manager with idempotency keys, explicit states, and retry limits.
- Provider-independent inference gateway (`mock`, `github_models`, `groq`, `openrouter`, `ollama`) with cost-control policy.
- Four specialized agents (`ResearchAgent`, `ContentStrategyAgent`, `TechnicalQAAgent`, `ReliabilityAgent`) with graceful degradation.
- Topic discovery, deduplication, central content registry, and 30-day (60-Reel) planner.
- Reel, Carousel, PDF Guide, and Caption generators and renderers.
- Deterministic, factual, media, and AI QA gates.
- Content-hashed local staging, Cloudflare R2 media uploads, QA-based automated approval, durable queue/history persistence, and a global `AUTO_PUBLISH` kill switch.

## Future Enhancements
- Live provider integration tests triggered manually via `workflow_dispatch`.
- Live Instagram Graph API adapter implementation and insights ingestion once explicitly approved.
