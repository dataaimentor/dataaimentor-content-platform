"""Lightweight sequential task orchestrator."""

from __future__ import annotations

from typing import Any

from content_platform.agents.base_agent import AgentResult, BaseAgent
from content_platform.core.event_manager import EventManager
from content_platform.core.task_manager import TaskManager
from content_platform.utils.logging import get_logger

logger = get_logger(__name__)


class Orchestrator:
    """Routes structured tasks to registered agents and manages lifecycle state."""

    def __init__(
        self,
        task_manager: TaskManager,
        event_manager: EventManager,
        agents: dict[str, BaseAgent],
    ) -> None:
        self.tasks = task_manager
        self.events = event_manager
        self.agents = agents

    def execute_task(
        self,
        agent_name: str,
        task_type: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
    ) -> tuple[dict[str, Any], AgentResult]:
        """Create, run, and finalize a single agent task."""
        if agent_name not in self.agents:
            raise KeyError(f"Unregistered agent: {agent_name}")

        agent = self.agents[agent_name]
        task = self.tasks.create_task(
            agent_name=agent_name,
            task_type=task_type,
            input_ref=payload,
            max_retries=agent.max_retries,
            idempotency_key=idempotency_key,
        )
        task_id = task["task_id"]
        self.events.emit("task_created", "orchestrator", {"task_id": task_id, "agent": agent_name})

        self.tasks.transition(task_id, "RUNNING", increment_attempt=True)
        result = agent.run(payload)

        final_task = self.tasks.transition(
            task_id,
            result.status,
            output_ref=result.data if result.success else None,
            error=result.error,
        )
        self.events.emit(
            "task_finished",
            "orchestrator",
            {
                "task_id": task_id,
                "agent": agent_name,
                "status": result.status,
                "used_fallback": result.used_fallback,
                "model_provider": result.model_provider,
                "model_name": result.model_name,
                "used_mock": result.used_mock,
                "used_model_fallback": result.used_model_fallback,
                "fallback_reason": result.fallback_reason,
            },
        )
        return final_task, result
