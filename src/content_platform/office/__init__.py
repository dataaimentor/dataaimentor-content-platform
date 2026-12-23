"""AI office ecosystem: org, voice Meet host, office OS. Open-source only."""
from .org import AGENTS, DEPARTMENTS, MANAGERS, allowed, call_tool, org_chart
from .office_os import ceo_intake, escalations, report, route_owner, self_heal, standup_turns, task_board
from .voice import AGENT_VOICES, InterruptionQueue, standup_voice_dry_run, synthesize, tts_engine
from .meet_host import MeetHost, healthcheck, pulse_setup_commands
__all__ = ["AGENTS", "DEPARTMENTS", "MANAGERS", "allowed", "call_tool", "org_chart",
           "ceo_intake", "escalations", "report", "route_owner", "self_heal",
           "standup_turns", "task_board", "AGENT_VOICES", "InterruptionQueue",
           "standup_voice_dry_run", "synthesize", "tts_engine", "MeetHost",
           "healthcheck", "pulse_setup_commands"]
from .skill_acquisition import detect_gap, outcome as skill_outcome, propose_skill, vet_candidate
