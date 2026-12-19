"""Department managers, groups, and dynamic worker-replica scaling.

Owner instruction (19 Dec 2026): scale AI agents to handle each task
where there is overhead, introduce a managing team / groups as
departments, and integrate a Python MCP for external connectors and
AI agents (see integrations/mcp_agent_server.py).

Model — core roster vs replicas:
- The 20 named core agents (agents/registry.py) remain the roster:
  8 departments x (maker + critic) + 4 monitors. No new named seats.
- Each department is a *group* run by a *manager*: the department's
  monitor agent holds the manager role (FactCheck manages research +
  script, Palette design + editing, Community voice + caption_pdf,
  AnalyticsFeedback qa + ops). Managers own queueing, replica
  scaling, pair consensus arbitration, and blackboard reporting for
  their group.
- Under overhead (queue depth, estimated task cost, wait), a manager
  spawns ephemeral *worker replicas* of a core agent
  (``hook_agent#2`` …). Replicas are instances of a core seat, not
  new agents: same skill, same fallback chain, same warn-not-block
  contract. They scale back down when idle.
- Caps are sensible and hard: per-agent, per-department, and global
  replica ceilings (env-overridable) so a burst can never fan out
  unbounded on GitHub Actions. At cap, tasks queue by priority —
  they are never dropped.

Execution: ``AgentFleet.dispatch`` queues; ``run_pending`` executes
queued tasks in parallel (thread pool sized to active replicas)
through registered handlers. Default handler is an honest planning
stub (records assignment); pipeline code registers real handlers per
agent id. Failures are warn-not-block: task result records the error,
the fleet keeps draining.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

from content_platform.agents.departments import (
    DEPARTMENTS, MONITORS, Blackboard, seat_of)

# Manager (monitor) -> departments they manage.
MANAGER_GROUPS: dict[str, tuple[str, ...]] = {
    manager: tuple(info["oversees"]) for manager, info in MONITORS.items()
}
DEPARTMENT_MANAGER: dict[str, str] = {
    dept: seats["monitor"] for dept, seats in DEPARTMENTS.items()}


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


@dataclass(frozen=True)
class ScalingPolicy:
    """Replica ceilings + scale triggers. Env-overridable, hard caps."""

    max_replicas_per_agent: int = 4
    max_replicas_per_department: int = 10
    max_replicas_global: int = 40
    # Spawn when queued tasks for an agent exceed active replicas by
    # this factor, or estimated queued overhead exceeds the budget.
    queue_per_replica: int = 2
    overhead_budget: float = 8.0
    idle_scale_down_seconds: float = 60.0

    @classmethod
    def from_env(cls) -> "ScalingPolicy":
        return cls(
            max_replicas_per_agent=_env_int("AGENT_MAX_REPLICAS_PER_AGENT", 4),
            max_replicas_per_department=_env_int(
                "AGENT_MAX_REPLICAS_PER_DEPARTMENT", 10),
            max_replicas_global=_env_int("AGENT_MAX_REPLICAS_GLOBAL", 40),
            queue_per_replica=_env_int("AGENT_QUEUE_PER_REPLICA", 2),
        )

    def desired_replicas(self, queued: int, queued_overhead: float,
                         active: int) -> int:
        """Pure autoscaler decision for one agent (unit-tested)."""
        if queued <= 0:
            return 1
        by_queue = -(-queued // max(1, self.queue_per_replica))
        by_overhead = int(queued_overhead // self.overhead_budget) + 1
        desired = max(1, by_queue, by_overhead, min(active, queued))
        return min(desired, self.max_replicas_per_agent)


def estimate_overhead(payload: Any) -> float:
    """Rough task cost: explicit estimate wins, else payload size.

    1.0 = one ordinary agent task. Scenes/items/bytes add overhead so
    heavy tasks trigger replicas sooner than light ones.
    """
    if isinstance(payload, dict):
        explicit = payload.get("overhead") or payload.get("estimated_cost")
        if explicit:
            try:
                return max(0.1, float(explicit))
            except (TypeError, ValueError):
                pass
        cost = 1.0
        for key in ("scenes", "items", "candidates", "tasks", "urls"):
            value = payload.get(key)
            if isinstance(value, list):
                cost += 0.25 * len(value)
        try:
            cost += len(json.dumps(payload, default=str)) / 20000.0
        except (TypeError, ValueError):
            pass
        return round(cost, 3)
    return 1.0


@dataclass
class WorkerReplica:
    replica_id: str          # e.g. hook_agent#2
    agent_id: str
    department: str
    manager: str
    spawned_at: float = field(default_factory=time.time)
    last_active_at: float = field(default_factory=time.time)
    tasks_completed: int = 0
    tasks_failed: int = 0
    busy: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentTask:
    task_id: str
    agent_id: str
    department: str
    manager: str
    payload: dict[str, Any]
    priority: int = 5        # lower = sooner
    overhead: float = 1.0
    status: str = "queued"   # queued|running|completed|failed
    replica_id: str = ""
    result: Any = None
    error: str = ""
    queued_at: float = field(default_factory=time.time)
    finished_at: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class DepartmentManager:
    """Manages one department group: queue, replicas, consensus."""

    def __init__(self, department: str, policy: ScalingPolicy,
                 fleet: "AgentFleet") -> None:
        self.department = department
        self.manager = DEPARTMENT_MANAGER[department]
        self.policy = policy
        self.fleet = fleet
        seats = DEPARTMENTS[department]
        self.members = (seats["maker"], seats["critic"])

    def status(self) -> dict[str, Any]:
        replicas = [r for r in self.fleet.replicas.values()
                    if r.department == self.department]
        queued = [t for t in self.fleet.tasks.values()
                  if t.department == self.department
                  and t.status == "queued"]
        return {
            "department": self.department,
            "manager": self.manager,
            "members": list(self.members),
            "owns": DEPARTMENTS[self.department]["owns"],
            "active_replicas": len(replicas),
            "replicas": [r.as_dict() for r in replicas],
            "queued_tasks": len(queued),
            "queued_overhead": round(sum(t.overhead for t in queued), 3),
            "cap": self.policy.max_replicas_per_department,
        }


class AgentFleet:
    """All department groups + managers + replica autoscaling."""

    def __init__(self, policy: ScalingPolicy | None = None,
                 blackboard: Blackboard | None = None) -> None:
        self.policy = policy or ScalingPolicy.from_env()
        self.blackboard = blackboard or Blackboard()
        self.managers = {dept: DepartmentManager(dept, self.policy, self)
                         for dept in DEPARTMENTS}
        self.replicas: dict[str, WorkerReplica] = {}
        self.tasks: dict[str, AgentTask] = {}
        self.handlers: dict[str, Callable[[AgentTask], Any]] = {}
        self._lock = threading.Lock()
        self._counters: dict[str, int] = {}

    # -- registry ----------------------------------------------------
    def register_handler(self, agent_id: str,
                         handler: Callable[[AgentTask], Any]) -> None:
        self.handlers[agent_id] = handler

    def department_of(self, agent_id: str) -> str:
        seat = seat_of(agent_id)
        if seat["pair_role"] == "monitor":
            # Monitors are managers; their own tasks run in the first
            # group they manage.
            return MANAGER_GROUPS[agent_id][0]
        if seat["department"] == "unassigned":
            raise ValueError(f"unknown agent {agent_id!r}")
        return seat["department"]

    # -- scaling -----------------------------------------------------
    def _spawn(self, agent_id: str, department: str) -> WorkerReplica | None:
        dept_count = sum(1 for r in self.replicas.values()
                         if r.department == department)
        if dept_count >= self.policy.max_replicas_per_department:
            return None
        if len(self.replicas) >= self.policy.max_replicas_global:
            return None
        agent_count = sum(1 for r in self.replicas.values()
                          if r.agent_id == agent_id)
        if agent_count >= self.policy.max_replicas_per_agent:
            return None
        self._counters[agent_id] = self._counters.get(agent_id, 0) + 1
        replica = WorkerReplica(
            replica_id=f"{agent_id}#{self._counters[agent_id]}",
            agent_id=agent_id, department=department,
            manager=DEPARTMENT_MANAGER[department])
        self.replicas[replica.replica_id] = replica
        return replica

    def scale_for(self, agent_id: str) -> list[WorkerReplica]:
        """Spawn replicas until desired count (within caps) is met."""
        department = self.department_of(agent_id)
        with self._lock:
            queued = [t for t in self.tasks.values()
                      if t.agent_id == agent_id and t.status == "queued"]
            active = [r for r in self.replicas.values()
                      if r.agent_id == agent_id]
            desired = self.policy.desired_replicas(
                len(queued), sum(t.overhead for t in queued), len(active))
            spawned = []
            while len(active) + len(spawned) < desired:
                replica = self._spawn(agent_id, department)
                if replica is None:      # at a hard cap: queue, never drop
                    break
                spawned.append(replica)
            if spawned and len(active) + len(spawned) > 1:
                self.blackboard.post(
                    DEPARTMENT_MANAGER[department], "decision",
                    f"{department} manager scaled {agent_id} to "
                    f"{len(active) + len(spawned)} replica(s) "
                    f"(queue={len(queued)}, overhead="
                    f"{sum(t.overhead for t in queued):.1f})")
            return spawned

    def scale_down_idle(self, now: float | None = None) -> list[str]:
        """Retire idle replicas beyond one per agent."""
        now = now or time.time()
        removed: list[str] = []
        with self._lock:
            by_agent: dict[str, list[WorkerReplica]] = {}
            for replica in self.replicas.values():
                by_agent.setdefault(replica.agent_id, []).append(replica)
            for replicas in by_agent.values():
                replicas.sort(key=lambda r: r.last_active_at, reverse=True)
                for replica in replicas[1:]:   # keep the warmest one
                    if (not replica.busy and now - replica.last_active_at
                            >= self.policy.idle_scale_down_seconds):
                        removed.append(replica.replica_id)
                        del self.replicas[replica.replica_id]
        return removed

    # -- dispatch ----------------------------------------------------
    def dispatch(self, agent_id: str, payload: dict[str, Any] | None = None,
                 priority: int = 5) -> AgentTask:
        department = self.department_of(agent_id)
        payload = dict(payload or {})
        task = AgentTask(
            task_id=uuid.uuid4().hex[:12], agent_id=agent_id,
            department=department, manager=DEPARTMENT_MANAGER[department],
            payload=payload, priority=int(priority),
            overhead=estimate_overhead(payload))
        with self._lock:
            self.tasks[task.task_id] = task
        self.scale_for(agent_id)
        return task

    def dispatch_batch(self, items: list[dict[str, Any]]) -> list[AgentTask]:
        return [self.dispatch(str(item["agent_id"]),
                              item.get("payload") or {},
                              int(item.get("priority", 5)))
                for item in items]

    def _default_handler(self, task: AgentTask) -> dict[str, Any]:
        return {"agent": task.agent_id, "department": task.department,
                "manager": task.manager, "status": "planned",
                "note": "no pipeline handler registered; assignment "
                        "recorded (register_handler for real work)",
                "payload_keys": sorted(task.payload)}

    def _execute(self, task: AgentTask) -> AgentTask:
        with self._lock:
            idle = [r for r in self.replicas.values()
                    if r.agent_id == task.agent_id and not r.busy]
            replica = idle[0] if idle else self._spawn(
                task.agent_id, task.department)
            if replica is None:   # caps full: run on the manager seat
                replica_id = f"{task.agent_id}#manager"
            else:
                replica.busy = True
                replica_id = replica.replica_id
            task.status, task.replica_id = "running", replica_id
        try:
            handler = self.handlers.get(task.agent_id, self._default_handler)
            task.result = handler(task)
            task.status = "completed"
        except Exception as exc:  # noqa: BLE001 - warn-not-block
            task.status, task.error = "failed", str(exc)
        finally:
            task.finished_at = time.time()
            with self._lock:
                replica = self.replicas.get(task.replica_id)
                if replica is not None:
                    replica.busy = False
                    replica.last_active_at = time.time()
                    if task.status == "completed":
                        replica.tasks_completed += 1
                    else:
                        replica.tasks_failed += 1
            self.blackboard.post(
                task.agent_id, "report",
                f"task {task.task_id} {task.status} on {task.replica_id}",
                warnings=1 if task.status == "failed" else 0)
        return task

    def run_pending(self, max_workers: int | None = None) -> list[AgentTask]:
        """Drain the queue in parallel across replicas/departments."""
        with self._lock:
            pending = sorted(
                (t for t in self.tasks.values() if t.status == "queued"),
                key=lambda t: (t.priority, t.queued_at))
        if not pending:
            return []
        for agent_id in {t.agent_id for t in pending}:
            self.scale_for(agent_id)
        workers = max_workers or min(
            max(1, len(self.replicas)), self.policy.max_replicas_global,
            len(pending))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(self._execute, pending))

    # -- status ------------------------------------------------------
    def status(self) -> dict[str, Any]:
        queued = [t for t in self.tasks.values() if t.status == "queued"]
        return {
            "core_agents": 20,
            "managers": {m: list(depts)
                         for m, depts in MANAGER_GROUPS.items()},
            "departments": {dept: mgr.status()
                            for dept, mgr in self.managers.items()},
            "active_replicas": len(self.replicas),
            "queued_tasks": len(queued),
            "caps": {
                "per_agent": self.policy.max_replicas_per_agent,
                "per_department": self.policy.max_replicas_per_department,
                "global": self.policy.max_replicas_global,
            },
        }
