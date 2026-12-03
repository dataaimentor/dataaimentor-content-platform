"""FastAPI backend for the Data AI Mentor Agent Command Center."""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from content_platform.agents.specialist_agent import SpecialistAgent
from content_platform.core.pipeline import ContentPipeline
from content_platform.core.task_manager import DuplicateTaskError
from content_platform.models.model_router import ModelPolicyError
from content_platform.utils.config_loader import PlatformConfig, load_platform_config


CORE_TASK_TYPES = {
    "research_agent": "research_topic",
    "content_strategy_agent": "plan_content",
    "technical_qa_agent": "evaluate_content",
    "reliability_agent": "evaluate_reliability",
}


def _read_catalog(root: Path) -> list[dict[str, Any]]:
    path = root / "config" / "agent_catalog.json"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return payload.get("agents", [])


def create_app(root_dir: str | Path | None = None) -> FastAPI:
    """Create an application instance; dependency construction is explicit for tests."""
    config: PlatformConfig = load_platform_config(root_dir)
    pipeline = ContentPipeline(config)
    catalog = _read_catalog(config.root_dir)

    for item in catalog:
        name = str(item.get("name", "")).strip()
        if not name or name in pipeline.orchestrator.agents or not item.get("enabled", True):
            continue
        pipeline.orchestrator.agents[name] = SpecialistAgent(
            name=name,
            description=str(item.get("description", "")),
            gateway=pipeline.gateway,
            state_manager=pipeline.state,
            agent_config=config.agents,
            model_alias=os.environ.get("AGENT_COMMAND_CENTER_MODEL_ALIAS", str(item.get("model_alias", "default_reasoning"))),
        )

    app = FastAPI(
        title="Data AI Mentor Agent Command Center",
        version="1.0.0",
        description="Live dashboard and API for the Data AI Mentor agent runtime.",
    )
    app.state.config = config
    app.state.pipeline = pipeline
    app.state.agent_catalog = catalog

    static_dir = Path(__file__).with_name("static")
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "healthy",
            "service": "agent-command-center",
            "brand": config.settings.get("brand_name", "Data AI Mentor"),
            "agents_loaded": len(pipeline.orchestrator.agents),
            "storage": "persistent-json",
            "publishing": "guarded-by-existing-publishing-safety",
        }

    @app.get("/api/overview")
    def overview() -> dict[str, Any]:
        tasks = pipeline.tasks.list_tasks()
        counts = Counter(task.get("status", "UNKNOWN") for task in tasks)
        active = sum(counts.get(state, 0) for state in ("CREATED", "QUEUED", "RUNNING"))
        events = pipeline.state.read_json(
            "memory/system_memory.json",
            default={"events": []},
        ).get("events", [])
        return {
            "agents_total": len(pipeline.orchestrator.agents),
            "agents_enabled": sum(1 for agent in pipeline.orchestrator.agents.values() if agent.enabled),
            "tasks_total": len(tasks),
            "tasks_active": active,
            "tasks_completed": counts.get("COMPLETED", 0),
            "tasks_failed": counts.get("FAILED", 0),
            "tasks_blocked": counts.get("BLOCKED", 0),
            "tasks_needs_review": counts.get("NEEDS_REVIEW", 0),
            "events_total": len(events),
            "task_counts": dict(counts),
        }

    @app.get("/api/agents")
    def agents() -> dict[str, Any]:
        rows = []
        for name, agent in pipeline.orchestrator.agents.items():
            item = next((entry for entry in catalog if entry.get("name") == name), {})
            try:
                resolved = pipeline.gateway.router.resolve(agent.model_alias)
                provider = resolved.provider
                model_id = resolved.model_id
                license_name = resolved.license_name
            except (KeyError, ValueError, ModelPolicyError):
                provider, model_id, license_name = "unresolved", "unresolved", "unknown"
            rows.append({
                "name": name,
                "group": item.get("group", "Core"),
                "description": item.get("description", getattr(agent, "description", name)),
                "enabled": bool(agent.enabled),
                "model_alias": agent.model_alias,
                "provider": provider,
                "model_id": model_id,
                "license": license_name,
                "kind": item.get("kind", "core"),
                "runtime": "connected",
            })
        return {"agents": rows}

    @app.get("/api/tasks")
    def tasks(limit: int = 100, status: str | None = None) -> dict[str, Any]:
        limit = max(1, min(limit, 500))
        rows = pipeline.tasks.list_tasks(status=status)
        rows.sort(key=lambda item: item.get("updated_at", ""), reverse=True)
        return {"tasks": rows[:limit], "total": len(rows)}

    @app.get("/api/events")
    def events(limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(limit, 500))
        rows = pipeline.state.read_json(
            "memory/system_memory.json",
            default={"events": []},
        ).get("events", [])
        return {"events": list(reversed(rows[-limit:]))}

    @app.post("/api/agents/{agent_name}/run")
    async def run_agent(agent_name: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
        if agent_name not in pipeline.orchestrator.agents:
            raise HTTPException(status_code=404, detail=f"Unknown agent: {agent_name}")
        agent = pipeline.orchestrator.agents[agent_name]
        if not agent.enabled:
            raise HTTPException(status_code=409, detail=f"Agent is disabled: {agent_name}")

        payload = body.get("payload", {})
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="'payload' must be a JSON object")
        task_type = str(body.get("task_type") or CORE_TASK_TYPES.get(agent_name, "specialist_task"))
        idempotency_key = body.get("idempotency_key")

        if agent_name == "research_agent":
            payload.setdefault("topic", "Agent Command Center test task")
            payload.setdefault("category", "AI Engineering")
        elif agent_name == "content_strategy_agent" and "brief" not in payload:
            raise HTTPException(status_code=422, detail="content_strategy_agent requires payload.brief")
        elif agent_name == "technical_qa_agent" and not payload:
            raise HTTPException(status_code=422, detail="technical_qa_agent requires a content payload")
        elif agent_name == "reliability_agent":
            payload.setdefault("health_summary", pipeline.health.get_summary())
        else:
            payload.setdefault("task", f"Execute specialist task for {agent_name}")

        try:
            task, result = await run_in_threadpool(
                pipeline.orchestrator.execute_task,
                agent_name,
                task_type,
                payload,
                idempotency_key,
            )
        except DuplicateTaskError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (ValueError, KeyError, ModelPolicyError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        return {
            "task": task,
            "result": {
                "agent_name": result.agent_name,
                "success": result.success,
                "status": result.status,
                "data": result.data,
                "error": result.error,
                "used_fallback": result.used_fallback,
            },
        }

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("content_platform.dashboard.app:app", host="127.0.0.1", port=8000, reload=True)
