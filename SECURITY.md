# Security & Safety Boundaries

- **No Committed Credentials**: `.env` is gitignored; only `.env.example` is tracked. Credentials are read from environment variables or GitHub Actions secrets.
- **Log Redaction**: `src/content_platform/utils/logging.py` filters all log messages and exceptions through `redact_secrets()`, masking env secrets and common token prefixes (`Bearer `, `gho_`, `gsk_`, `sk-`).
- **Publishing Guardrails**: `AUTO_PUBLISH` defaults to `false` in both `config/settings.json` and `.env.example`. `assert_publishing_allowed()` blocks any publish attempt unless `AUTO_PUBLISH=true` AND `approval_status == "approved"`.
- **Isolation**: This platform does not touch, modify, or connect to the three existing Data AI Mentor repositories or their publishing pipelines.
