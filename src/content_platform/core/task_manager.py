"""Lightweight task manager with explicit states, idempotency, and retry limits."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from content_platform.core.state_manager import StateManager

VALID_TASK_STATES = (
    "CREATED",
    "QUEUED",
    "RUNNING",
    "COMPLETED",
    "FAILED",
    "BLOCKED",
    "NEEDS_REVIEW",
)

ACTIVE_TASK_STATES = ("CREATED", "QUEUED", "RUNNING")


class DuplicateTaskError(RuntimeError):
    """Raised when attempting to create a duplicate active task."""


class TaskManager:
    """Manages persistent agent tasks in data/tasks/agent_tasks.json."""

    TASKS_FILE = "tasks/agent_tasks.json"
    SCHEMA_FILE = "agent_task.schema.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def _load(self) -> dict[str, Any]:
        return self.state.read_json(self.TASKS_FILE, default={"version": "1.0", "tasks": []})

    def _save(self, data: dict[str, Any]) -> None:
        self.state.write_json_atomic(self.TASKS_FILE, data)

    def create_task(
        self,
        agent_name: str,
        task_type: str,
        input_ref: str | dict[str, Any],
        max_retries: int = 2,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Create and persist a new task, preventing duplicate active tasks."""
        data = self._load()
        tasks: list[dict[str, Any]] = data.setdefault("tasks", [])

        if idempotency_key:
            for existing in tasks:
                if (
                    existing.get("idempotency_key") == idempotency_key
                    and existing.get("status") in ACTIVE_TASK_STATES
                ):
                    raise DuplicateTaskError(
                        f"Active task already exists for idempotency_key={idempotency_key}: {existing['task_id']}"
                    )

        now = datetime.now(timezone.utc).isoformat()
        task: dict[str, Any] = {
            "task_id": f"task-{uuid.uuid4().hex[:12]}",
            "idempotency_key": idempotency_key or f"{agent_name}:{task_type}:{uuid.uuid4().hex[:8]}",
            "created_at": now,
            "updated_at": now,
            "agent_name": agent_name,
            "task_type": task_type,
            "input_ref": input_ref,
            "output_ref": None,
            "attempt_count": 0,
            "max_retries": max_retries,
            "status": "CREATED",
            "error": None,
        }
        self.state.validate(task, self.SCHEMA_FILE)
        tasks.append(task)
        self._save(data)
        return task

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        """Retrieve a task by ID."""
        data = self._load()
        for task in data.get("tasks", []):
            if task["task_id"] == task_id:
                return task
        return None

    def list_tasks(self, status: str | None = None) -> list[dict[str, Any]]:
        """List all tasks, optionally filtered by status."""
        tasks = self._load().get("tasks", [])
        if status is None:
            return tasks
        return [t for t in tasks if t.get("status") == status]

    def transition(
        self,
        task_id: str,
        new_status: str,
        output_ref: str | dict[str, Any] | None = None,
        error: str | None = None,
        increment_attempt: bool = False,
    ) -> dict[str, Any]:
        """Update task state and validate against the task schema."""
        if new_status not in VALID_TASK_STATES:
            raise ValueError(f"Invalid task status: {new_status}")

        data = self._load()
        for task in data.get("tasks", []):
            if task["task_id"] == task_id:
                if increment_attempt:
                    task["attempt_count"] += 1
                task["status"] = new_status
                task["updated_at"] = datetime.now(timezone.utc).isoformat()
                if output_ref is not None:
                    task["output_ref"] = output_ref
                task["error"] = error
                self.state.validate(task, self.SCHEMA_FILE)
                self._save(data)
                return task
        raise KeyError(f"Task not found: {task_id}")

    def can_retry(self, task: dict[str, Any]) -> bool:
        """Return True if attempt_count <= max_retries."""
        return int(task.get("attempt_count", 0)) <= int(task.get("max_retries", 0))
