"""Structured logging with automatic secret redaction."""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any

_SECRET_ENV_KEYS = (
    "GITHUB_TOKEN",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
    "R2_ACCESS_KEY_ID",
    "R2_SECRET_ACCESS_KEY",
    "INSTAGRAM_ACCESS_TOKEN",
    "META_ACCESS_TOKEN",
    "META_APP_SECRET",
    "META_WEBHOOK_VERIFY_TOKEN",
    "ZAPIER_PUBLISH_WEBHOOK_URL",
)

_TOKEN_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"\b(gh[opsu]_[A-Za-z0-9]{10,})\b"),
    re.compile(r"\b(gsk_[A-Za-z0-9]{10,})\b"),
    re.compile(r"\b(sk-[A-Za-z0-9\-_]{10,})\b"),
]


def redact_secrets(text: str) -> str:
    """Redact known environment secrets and common API token patterns."""
    masked = text
    for env_key in _SECRET_ENV_KEYS:
        val = os.environ.get(env_key, "")
        if val and len(val) >= 6:
            masked = masked.replace(val, f"[REDACTED:{env_key}]")
    for pattern in _TOKEN_PATTERNS:
        masked = pattern.sub(lambda m: f"{m.group(1)[:6]}...[REDACTED]" if m.lastindex else "[REDACTED]", masked)
    return masked


class SecretRedactingFilter(logging.Filter):
    """Logging filter that strips secrets from log messages and args."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(redact_secrets(a) if isinstance(a, str) else a for a in record.args)
            elif isinstance(record.args, dict):
                record.args = {
                    k: (redact_secrets(v) if isinstance(v, str) else v)
                    for k, v in record.args.items()
                }
        return True


class JsonFormatter(logging.Formatter):
    """Emit structured single-line JSON log records."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def get_logger(name: str, json_format: bool = False, level: int = logging.INFO) -> logging.Logger:
    """Return a configured logger with secret redaction enabled."""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.addFilter(SecretRedactingFilter())
        if json_format:
            handler.setFormatter(JsonFormatter())
        else:
            handler.setFormatter(
                logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
            )
        logger.addHandler(handler)
    logger.propagate = False
    return logger


def loud_model_warning(message: str) -> None:
    """Make a model fallback impossible to miss in a run log.

    Emits a GitHub Actions ``::warning::`` annotation (visible on the run
    summary, not buried in step output) plus a plain stderr line locally.
    Never include secrets in ``message``; it is redacted defensively anyway.
    """
    import sys

    text = redact_secrets(" ".join(str(message).split()))
    get_logger("model").warning("MODEL WARNING: %s", text)
    if os.environ.get("GITHUB_ACTIONS", "").strip().lower() == "true":
        print(f"::warning title=Model fallback::{text}", flush=True)
    print(f"⚠️ MODEL WARNING: {text}", file=sys.stderr, flush=True)
