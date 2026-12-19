"""Department managers/groups, replica scaling, Python MCP server."""
import json
import time

from content_platform.agents.departments import DEPARTMENTS, departments_as_dicts
from content_platform.agents.registry import AGENTS
from content_platform.agents.scaling import (
    DEPARTMENT_MANAGER, MANAGER_GROUPS, AgentFleet, ScalingPolicy,
    estimate_overhead)
from content_platform.integrations import mcp_agent_server as server


def test_core_roster_unchanged_managers_cover_all_departments():
    assert len(AGENTS) == 20
    assert set(DEPARTMENT_MANAGER) == set(DEPARTMENTS)
    assert sorted(d for depts in MANAGER_GROUPS.values() for d in depts) \
        == sorted(DEPARTMENTS)
    for record in departments_as_dicts():
        assert record["manager"] == record["monitor"]
        assert record["group"] == [record["maker"], record["critic"]]


def test_autoscaler_decisions_and_caps():
    policy = ScalingPolicy()
    assert policy.desired_replicas(0, 0, 0) == 1
    assert policy.desired_replicas(2, 2, 1) == 1
    assert policy.desired_replicas(8, 8, 1) == 4
    assert policy.desired_replicas(100, 100, 1) == 4  # per-agent cap
    assert estimate_overhead({"scenes": [1] * 8}) > 2
    assert estimate_overhead({"overhead": 9}) == 9


def test_burst_spawns_capped_replicas_and_drains_in_parallel():
    fleet = AgentFleet(ScalingPolicy(max_replicas_per_agent=3,
                                     max_replicas_per_department=5,
                                     max_replicas_global=6))
    seen = []
    fleet.register_handler("hook_agent",
                           lambda task: seen.append(task.task_id) or {"ok": 1})
    tasks = fleet.dispatch_batch(
        [{"agent_id": "hook_agent", "payload": {"i": i}} for i in range(12)])
    assert len([r for r in fleet.replicas.values()
                if r.agent_id == "hook_agent"]) == 3
    done = fleet.run_pending()
    assert len(done) == 12 and all(t.status == "completed" for t in done)
    assert len(seen) == 12
    assert all(t.manager == "fact_check" for t in tasks)
    assert fleet.status()["caps"]["global"] == 6


def test_department_and_global_caps_queue_never_drop():
    fleet = AgentFleet(ScalingPolicy(max_replicas_per_agent=4,
                                     max_replicas_per_department=2,
                                     max_replicas_global=2))
    fleet.dispatch_batch(
        [{"agent_id": a, "payload": {"overhead": 50}}
         for a in ("hook_agent", "scriptwriter")] * 4)
    assert len(fleet.replicas) <= 2
    assert fleet.status()["queued_tasks"] == 8
    assert len(fleet.run_pending()) == 8


def test_handler_failure_warn_not_block_and_scale_down():
    fleet = AgentFleet(ScalingPolicy(idle_scale_down_seconds=0))
    fleet.register_handler("qa_critic",
                           lambda task: (_ for _ in ()).throw(ValueError("x")))
    fleet.dispatch_batch([{"agent_id": "qa_critic", "payload": {}}
                          for _ in range(6)])
    done = fleet.run_pending()
    assert all(t.status == "failed" and t.error == "x" for t in done)
    for replica in fleet.replicas.values():
        replica.last_active_at = time.time() - 10
    retired = fleet.scale_down_idle()
    assert retired and len(fleet.replicas) == 1


def test_mcp_tools_resources_prompts():
    init = server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init["result"]["serverInfo"]["name"] == \
        "dataaimentor-python-agent-mcp"
    tools = {t["name"] for t in
             server.handle({"id": 2, "method": "tools/list"})["result"]["tools"]}
    assert {"list_agents", "dispatch_task", "dispatch_batch",
            "fleet_status", "list_connectors", "connector_call",
            "blackboard_post"} <= tools
    agents = server.call_tool("list_agents", {})
    assert agents["core_agents"] == 20
    hook = next(a for a in agents["agents"] if a["id"] == "hook_agent")
    assert hook["manager"] == "fact_check" and hook["department"] == "script"
    out = server.call_tool("dispatch_batch", {
        "tasks": [{"agent_id": "visual_director",
                   "payload": {"scenes": [1] * 10}} for _ in range(6)]})
    assert all(t["status"] == "completed" for t in out["tasks"])
    assert out["active_replicas"] >= 2
    assert server.call_tool("dispatch_task",
                            {"agent_id": "nope"})["error"]
    resources = server.handle(
        {"id": 3, "method": "resources/list"})["result"]["resources"]
    assert {r["uri"] for r in resources} >= {
        "agents://registry", "connectors://external"}
    read = server.read_resource("agents://fleet")
    assert json.loads(read["contents"][0]["text"])["core_agents"] == 20
    prompt = server.get_prompt("dispatch_to_department", {"job": "hooks"})
    assert "fact_check" in prompt["messages"][0]["content"]["text"]


def test_mcp_external_connectors_allowlisted_disabled_by_default():
    connectors = server.call_tool("list_connectors", {})
    assert "github" in connectors["servers"]
    assert connectors["servers"]["python-agent-mcp"]["enabled"] is True
    # External connectors stay off until enabled + env secrets supplied.
    out = server.call_tool("connector_call", {
        "connector": "github", "tool": "search_repositories",
        "arguments": {"query": "mcp"}})
    assert "error" in out
    assert "error" in server.call_tool(
        "connector_call", {"connector": "not-allowlisted", "tool": "x"})
