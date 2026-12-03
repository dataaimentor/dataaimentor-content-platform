from pathlib import Path

from fastapi.testclient import TestClient

from content_platform.dashboard.app import create_app


ROOT = Path(__file__).resolve().parents[2]


def test_dashboard_health_and_static_shell():
    client = TestClient(create_app(ROOT))
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert client.get("/").status_code == 200


def test_all_thirty_agents_are_registered_in_runtime():
    client = TestClient(create_app(ROOT))
    response = client.get("/api/agents")
    assert response.status_code == 200
    agents = response.json()["agents"]
    assert len(agents) == 30
    assert len({agent["name"] for agent in agents}) == 30
    assert all(agent["runtime"] == "connected" for agent in agents)


def test_specialist_agent_execution_creates_persistent_task():
    client = TestClient(create_app(ROOT))
    response = client.post(
        "/api/agents/trend_scout_agent/run",
        json={"payload": {"task": "Identify five current data engineering topics"}},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["task"]["agent_name"] == "trend_scout_agent"
    assert result["task"]["task_id"].startswith("task-")
    assert result["result"]["agent_name"] == "trend_scout_agent"
    assert client.get("/api/tasks").json()["total"] >= 1
