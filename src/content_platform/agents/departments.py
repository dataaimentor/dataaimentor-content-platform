"""Department structure: 2 agents per department + monitor agents.

18 Dec 2026 restructure (user): designing, editing etc. each get two
agents collaborating via MCP, with monitor agents overseeing and pair
consensus resolving confusion. The roster stays exactly the 20 core
agents — 8 departments x (maker + critic/partner) = 16, plus 4 monitors
= 20. No agent is invented or dropped; every core agent has exactly one
department pair seat or one monitor seat.

Collaboration: agents post their report to a shared blackboard (the
spec is the shared document; the blackboard is the message log). The
same blackboard is exposed over MCP (integrations/mcp_skill_server.py:
blackboard_post/read, department_status, pair_consensus) so external
agents/tools collaborate through the identical protocol.

Consensus rule (publish-by-default): maker proposes, critic reviews.
- No critic blockers            -> "agreed"
- Critic warnings only          -> "agreed_with_warnings" (ship, log)
- Critic blockers, non-catastrophic -> monitor arbitrates:
  "monitor_override_publish" (warn-not-block; slot never empties)
- Catastrophic blocker (false claim / exact duplicate / broken media,
  enforced by quality_gate)     -> "escalated_catastrophic" (blocks)
Confusion (missing partner report, contradictory notes) is resolved by
the pair re-reading the blackboard; if still unresolved the monitor's
decision above is final and recorded in the audit trail.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

# department -> (maker agent id, critic/partner agent id, monitor agent id)
DEPARTMENTS: dict[str, dict[str, Any]] = {
    "research": {"maker": "topic_scout", "critic": "opportunity_scout",
                 "monitor": "fact_check",
                 "owns": "topic, archetype, verified opportunities"},
    "script": {"maker": "hook_agent", "critic": "scriptwriter",
               "monitor": "fact_check",
               "owns": "hook, 10-micro-scene structure, promise==delivered"},
    "design": {"maker": "visual_director", "critic": "uniqueness_agent",
               "monitor": "palette_agent",
               "owns": "format, palette/theme, fonts, layout, sticker pack"},
    "editing": {"maker": "storyboard_agent", "critic": "motion_agent",
                "monitor": "palette_agent",
                "owns": "ShotCraft recipes, motion density, poster/outro"},
    "voice": {"maker": "voice_agent", "critic": "typography_agent",
              "monitor": "community_agent",
              "owns": "English translation-safe voice, captions readability"},
    "caption_pdf": {"maker": "caption_cta", "critic": "pdf_agent",
                    "monitor": "community_agent",
                    "owns": "keyword first line, per-reel PDF, comment-to-DM"},
    "qa": {"maker": "qa_critic", "critic": "frame_qa_critic",
           "monitor": "analytics_feedback",
           "owns": "promise/muted/clutter/frame QA, sticker cap"},
    "ops": {"maker": "publisher_agent", "critic": "archivist_agent",
            "monitor": "analytics_feedback",
            "owns": "publish readiness, archive, workflow self-heal"},
}

MONITORS: dict[str, dict[str, Any]] = {
    "fact_check": {"oversees": ["research", "script"],
                   "owns": "truth: false/unverified claims are catastrophic"},
    "palette_agent": {"oversees": ["design", "editing"],
                      "owns": "contrast/legibility of generated palettes"},
    "community_agent": {"oversees": ["voice", "caption_pdf"],
                        "owns": "audience: pinned comment, DM delivery plan"},
    "analytics_feedback": {"oversees": ["qa", "ops"],
                           "owns": "growth: comments/1k, double down/kill"},
}

# Skills every agent carries, plus department-specific skills. All skill
# ids must exist in skills/registry.json (checked in tests).
COMMON_SKILLS = ("department-collaboration", "qa-critique")
DEPARTMENT_SKILLS: dict[str, tuple[str, ...]] = {
    "research": ("topic-scout", "opportunity-verification", "analytics-feedback"),
    "script": ("hook-writing", "script-structure", "fact-check"),
    "design": ("visual-direction", "uniqueness", "palette", "typography",
               "sticker-packs"),
    "editing": ("shotcraft", "motion-animation", "sticker-packs",
                "visual-direction"),
    "voice": ("script-structure", "typography", "caption-cta"),
    "caption_pdf": ("caption-cta", "pdf-generation", "community"),
    "qa": ("qa-critique", "shotcraft", "sticker-packs", "fact-check"),
    "ops": ("publishing", "archiving", "analytics-feedback", "community"),
}
MONITOR_SKILLS: dict[str, tuple[str, ...]] = {
    "fact_check": ("fact-check", "opportunity-verification"),
    "palette_agent": ("palette", "uniqueness", "sticker-packs"),
    "community_agent": ("community", "caption-cta", "pdf-generation"),
    "analytics_feedback": ("analytics-feedback", "topic-scout"),
}


def seat_of(agent_id: str) -> dict[str, str]:
    """Department seat for an agent: pair role or monitor."""
    for dept, seats in DEPARTMENTS.items():
        if seats["maker"] == agent_id:
            return {"department": dept, "pair_role": "maker",
                    "partner": seats["critic"], "monitor": seats["monitor"]}
        if seats["critic"] == agent_id:
            return {"department": dept, "pair_role": "critic",
                    "partner": seats["maker"], "monitor": seats["monitor"]}
    if agent_id in MONITORS:
        return {"department": "monitor", "pair_role": "monitor",
                "partner": "", "monitor": agent_id}
    return {"department": "unassigned", "pair_role": "", "partner": "",
            "monitor": ""}


def skills_for(agent_id: str, primary_skill: str) -> tuple[str, ...]:
    seat = seat_of(agent_id)
    extra = (MONITOR_SKILLS.get(agent_id, ())
             if seat["pair_role"] == "monitor"
             else DEPARTMENT_SKILLS.get(seat["department"], ()))
    seen: list[str] = []
    for skill in (primary_skill, *extra, *COMMON_SKILLS):
        if skill and skill not in seen:
            seen.append(skill)
    return tuple(seen)


@dataclass
class BlackboardMessage:
    agent: str
    department: str
    kind: str            # report | proposal | critique | decision
    summary: str
    warnings: int = 0
    blockers: int = 0


class Blackboard:
    """Shared spec/blackboard agents collaborate through (MCP-exposed)."""

    def __init__(self) -> None:
        self.messages: list[BlackboardMessage] = []

    def post(self, agent: str, kind: str, summary: str,
             warnings: int = 0, blockers: int = 0) -> dict[str, Any]:
        msg = BlackboardMessage(
            agent=agent, department=seat_of(agent)["department"], kind=kind,
            summary=str(summary)[:500], warnings=int(warnings),
            blockers=int(blockers))
        self.messages.append(msg)
        return asdict(msg)

    def read(self, department: str | None = None,
             agent: str | None = None) -> list[dict[str, Any]]:
        return [asdict(m) for m in self.messages
                if (department is None or m.department == department)
                and (agent is None or m.agent == agent)]

    def department_status(self) -> dict[str, Any]:
        return {dept: consensus_for(dept, self.messages)
                for dept in DEPARTMENTS}

    def as_dict(self) -> dict[str, Any]:
        return {"messages": [asdict(m) for m in self.messages],
                "departments": self.department_status(),
                "monitors": MONITORS}


def consensus_for(department: str,
                  messages: list[BlackboardMessage]) -> dict[str, Any]:
    """Pair consensus for one department from blackboard reports."""
    seats = DEPARTMENTS[department]
    by_agent = {m.agent: m for m in messages if m.kind == "report"}
    maker, critic = by_agent.get(seats["maker"]), by_agent.get(seats["critic"])
    base = {"department": department, "maker": seats["maker"],
            "critic": seats["critic"], "monitor": seats["monitor"],
            "owns": seats["owns"]}
    if maker is None or critic is None:
        missing = [a for a, m in ((seats["maker"], maker),
                                  (seats["critic"], critic)) if m is None]
        return {**base, "status": "awaiting_pair", "missing": missing,
                "decision": "monitor waits for pair; publish-by-default"}
    blockers = maker.blockers + critic.blockers
    warnings = maker.warnings + critic.warnings
    if blockers:
        return {**base, "status": "monitor_override_publish",
                "warnings": warnings, "blockers": blockers,
                "decision": f"{seats['monitor']} arbitrates: warn-not-block, "
                            "ship (catastrophic classes block in QualityGate)"}
    if warnings:
        return {**base, "status": "agreed_with_warnings",
                "warnings": warnings, "blockers": 0,
                "decision": "pair consensus: ship, warnings logged"}
    return {**base, "status": "agreed", "warnings": 0, "blockers": 0,
            "decision": "pair consensus: ship"}


def departments_as_dicts() -> list[dict[str, Any]]:
    # Manager/group view (19 Dec 2026 scaling): the monitor is the
    # department manager; maker+critic are its group. Replica scaling
    # lives in agents/scaling.py (AgentFleet / DepartmentManager).
    return [{"department": dept, **seats,
             "manager": seats["monitor"],
             "group": [seats["maker"], seats["critic"]],
             "skills": list(DEPARTMENT_SKILLS[dept])}
            for dept, seats in DEPARTMENTS.items()]
