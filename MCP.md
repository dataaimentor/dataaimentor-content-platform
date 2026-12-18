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
