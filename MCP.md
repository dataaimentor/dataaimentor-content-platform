# MCP connections (open-source)

Platform agents can reach external services through Model Context Protocol
servers declared in `config/mcp_servers.json` (filesystem, GitHub, Postgres,
Google Drive, Playwright browser, memory). Client:
`src/content_platform/integrations/mcp_client.py` (stdlib JSON-RPC over stdio).

Rules:
- Disabled by default (`"enabled": false` globally and per server).
- Credentials only via environment/secrets named in each server's `env_keys`
  (GitHub Actions secrets / local env). Never commit values.
- Allowlist only: agents can connect solely to servers in the config.
- Prefer read-only scopes (e.g. Postgres read-only user) for analytics agents.

Enable: set `"enabled": true` globally and on the server, export its env
keys, then `McpRegistry.load(...).connect("github")`.

Topic bank mined from competitor skills/MCP/integration patterns lives in
`config/topic_bank.json` (original topics, patterns only).

## Department collaboration server (enabled)
`shotcraft-remotion` (stdlib, `integrations/mcp_skill_server.py`) also
exposes the department blackboard: `list_departments`, `list_skills`,
`blackboard_post`, `blackboard_read`, `department_status`,
`pair_consensus` — maker/critic pairs collaborate and monitors arbitrate
through the same protocol MotionStudio uses in-process.

## Python agent MCP server (enabled, internal)
`python-agent-mcp` (`integrations/mcp_agent_server.py`, stdlib
JSON-RPC, MCP 2024-11-05) is the integration point for AI agents and
external connectors: agent registry (20 core agents, department
groups + managers, skills, fallback chains), task dispatch with
dynamic replica scaling under overhead (caps 4/agent, 10/department,
40 global; `agents/scaling.py`), shared blackboard + pair consensus,
and an allowlisted proxy to the external connectors above
(`list_connectors`, `connector_list_tools`, `connector_call` —
external servers stay disabled until enabled with env secrets).
Tools + resources (`agents://registry|departments|fleet|blackboard`,
`connectors://external`, `skills://registry`) + prompts.
Run: `PYTHONPATH=src python3 -m content_platform.integrations.mcp_agent_server`
