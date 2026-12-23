# Research/download + Copyright QA agents
Free/open-source only, no Muse inference in runtime, guides untouched.
- `research/` ResearchScout: web_search (DDG/Wikipedia/Openverse/GitHub/
  arXiv/RSS), fetch_url (SSRF guard, robots, rate limit, size/type caps),
  download_asset (safe extensions, sha256 dedupe, licence/provenance in
  data/research/index.jsonl), extract, briefs shared to common channel;
  script/hook/design consume via latest_briefs.
- `copyright_qa/` CopyrightQAAgent + rectify_loop: licence allowlist,
  exact-phrase web search, source similarity, trademark, music
  provenance/Chromaprint-optional. Issues -> owner agent task in common
  channel -> fix -> re-QA, max 3 rounds, CEO only if unresolved.
  Wired into guides_lesson QA as `copyright_gate(reel_meta, channel)`.
- MCP: `research_tool`, `copyright_tool` in mcp_agent_server;
  servers research-scout + copyright-qa in config/mcp_servers.json.
- CLI: scripts/research_scout.py "topic" [--download] [--share];
  scripts/copyright_qa.py reel.json [--channel data/agent_channel/channel.jsonl]
Limits: DDG HTML + Openverse anonymous can rate-limit (429 observed); exact-phrase search is evidence, not
legal proof; fpcalc optional; no reverse-image search API free/reliable
(Openverse licence verify used instead).
