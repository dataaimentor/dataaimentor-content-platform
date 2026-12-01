# Security & Safety Boundaries

- **No Committed Credentials**: `.env` is gitignored; only `.env.example` is tracked. Credentials are read from environment variables or GitHub Actions secrets.
- **Log Redaction**: `src/content_platform/utils/logging.py` filters all log messages and exceptions through `redact_secrets()`, masking env secrets and common token prefixes (`Bearer `, `gho_`, `gsk_`, `sk-`).
- **Global Kill Switch**: `AUTO_PUBLISH=false` blocks all application automation workflows and is an unconditional runtime publishing stop; callers cannot override an explicit false.
- **Automated QA Approval**: New queue entries are approved only after deterministic, factual, media, and AI QA checks pass. Failed QA or unavailable durable media blocks publishing. No human approval step is used.
- **Isolation**: This platform does not touch, modify, or connect to the three existing Data AI Mentor repositories or their publishing pipelines.
