"""Agent channel + daily standup for the 20 core agents.

``channel`` is the append-only JSONL room agents post tasks, blockers,
decisions and replies into; ``standup`` turns that real state into the
16:00 IST minutes + per-agent TTS script. See
``skills/agent-standup/SKILL.md`` for the protocol.
"""
from content_platform.agent_channel.channel import (
    DEFAULT_CHANNEL_PATH,
    MONITOR_AGENTS,
    AgentChannel,
    monitor_for,
)
from content_platform.agent_channel.standup import (
    generate_standup,
    load_agents,
    render_markdown,
    synthesize_audio,
    write_minutes,
)

__all__ = [
    "AgentChannel",
    "DEFAULT_CHANNEL_PATH",
    "MONITOR_AGENTS",
    "generate_standup",
    "load_agents",
    "monitor_for",
    "render_markdown",
    "synthesize_audio",
    "write_minutes",
]
