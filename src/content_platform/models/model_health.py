"""Model health tracking and telemetry storage."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from content_platform.core.state_manager import StateManager


class ModelHealthTracker:
    """Tracks model call successes, failures, rate limits, and latencies."""

    MEMORY_FILE = "memory/system_memory.json"

    def __init__(self, state_manager: StateManager | None = None, max_records: int = 300) -> None:
        self.state = state_manager
        self.max_records = max_records
        self._stats: dict[str, dict[str, Any]] = {}

    def record(
        self,
        model_key: str,
        provider: str,
        success: bool,
        latency_ms: float = 0.0,
        error_type: str | None = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
    ) -> None:
        """Record a single model invocation outcome."""
        stat = self._stats.setdefault(
            model_key,
            {
                "provider": provider,
                "calls": 0,
                "successes": 0,
                "failures": 0,
                "rate_limits": 0,
                "total_latency_ms": 0.0,
                "last_error": None,
            },
        )
        stat["calls"] += 1
        stat["total_latency_ms"] += latency_ms
        if success:
            stat["successes"] += 1
        else:
            stat["failures"] += 1
            stat["last_error"] = error_type
            if error_type == "RateLimitError":
                stat["rate_limits"] += 1

        if self.state is not None:
            data = self.state.read_json(
                self.MEMORY_FILE,
                default={"version": "1.0", "model_telemetry": [], "events": []},
            )
            telemetry = data.setdefault("model_telemetry", [])
            telemetry.append(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "model_key": model_key,
                    "provider": provider,
                    "success": success,
                    "latency_ms": latency_ms,
                    "error_type": error_type,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                }
            )
            if len(telemetry) > self.max_records:
                data["model_telemetry"] = telemetry[-self.max_records :]
            self.state.write_json_atomic(self.MEMORY_FILE, data)

    def get_summary(self) -> dict[str, dict[str, Any]]:
        """Return per-model health summary."""
        summary: dict[str, dict[str, Any]] = {}
        for key, stat in self._stats.items():
            calls = stat["calls"]
            summary[key] = {
                **stat,
                "success_rate": round(stat["successes"] / calls, 3) if calls else 0.0,
                "avg_latency_ms": round(stat["total_latency_ms"] / calls, 2) if calls else 0.0,
            }
        return summary
