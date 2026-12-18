# Agent Architecture

All agents communicate through structured task records (`schemas/agent_task.schema.json`) managed by `TaskManager` and executed sequentially by `Orchestrator`.

## Agents

1. **`research_agent` (`ResearchAgent`)**
   - **Purpose**: Produces evidence-backed research briefs (`schemas/research_brief.schema.json`).
   - **Controls**: `enabled`, `model_alias`, `timeout_seconds`, `max_retries` in `config/agent_config.json`.
   - **Fallback**: Produces a schema-valid deterministic brief when disabled or on inference failure.

2. **`content_strategy_agent` (`ContentStrategyAgent`)**
   - **Purpose**: Selects format, archetype, hook, target audience, and companion formats from a research brief.
   - **Fallback**: Returns a structured deterministic strategy recommendation.

3. **`technical_qa_agent` (`TechnicalQAAgent`)**
   - **Purpose**: Independently evaluates technical correctness, educational clarity, evidence quality, and critical blockers.
   - **Blocking**: Returns `BLOCKED` task status if `critical_blockers` is non-empty or `approval_recommendation == "reject"`.

4. **`reliability_agent` (`ReliabilityAgent`)**
   - **Purpose**: Evaluates `ModelHealthTracker` telemetry and recommends safe non-paid fallbacks when failure rates rise.

## Task Lifecycle States

`CREATED` → `QUEUED` → `RUNNING` → `COMPLETED` | `FAILED` | `BLOCKED` | `NEEDS_REVIEW`

## 20-Agent Reel Roster + Ops Monitor

Exactly 20 named agents (`src/content_platform/agents/registry.py`: role,
skill, inputs, outputs, fallback, implementation depth) run on every reel
via `MotionStudio.run` (`agents/motion_studio.py`), each leaving an audit
entry in `spec["motion_studio"]["agent_audit"]`. All are warn-not-block
(publish-by-default); only catastrophic failures block, enforced by
`quality/quality_gate.py`. Roster: TopicScout, OpportunityScout, HookAgent,
Scriptwriter, FactCheckAgent, VisualDirector, StoryboardAgent,
UniquenessAgent, TypographyAgent, PaletteAgent, MotionAgent, VoiceAgent,
CaptionCtaAgent, PdfAgent, QaCritic, FrameQaCritic, AnalyticsFeedbackAgent,
CommunityAgent, PublisherAgent (manifest scaffold; executor publishes),
ArchivistAgent (manifest; ArchiveManager writes). The 4 orchestrated agents
above remain the LLM task layer feeding this roster.

Ops: `scripts/workflow_monitor.py` + `src/content_platform/ops/monitor.py`
+ `config/ops_playbooks.json` poll GitHub Actions, classify failures
(model_id, font_fetch, render_timeout, qa_block, publish_meta, disk, tts,
unknown), rerun failed jobs with backoff/max attempts, alert to
`data/ops/alerts.jsonl`, and open deduped issues when self-heal is
exhausted. Runs via `OPS_MONITOR=1` in `scripts/run_pipeline.py` (no new
workflow needed) or `.github/workflows/ops_monitor.yml` if pushable.

## Departments: 2 agents each + monitors (18 Dec 2026)
8 departments x (maker + critic/partner) + 4 monitors = the same 20 core
agents (`agents/departments.py`): research topic/opportunity, script
hook/scriptwriter, design visual_director/uniqueness (format, palette/
theme, fonts, sticker pack), editing storyboard/motion, voice
voice/typography, caption_pdf caption/pdf, qa qa/frame_qa, ops
publisher/archivist. Monitors: fact_check (research/script),
palette_agent (design/editing), community_agent (voice/caption_pdf),
analytics_feedback (qa/ops). Pairs collaborate via the shared blackboard
(spec = shared document, per-agent reports; same protocol over MCP:
blackboard_post/read, department_status, pair_consensus,
list_departments, list_skills in `integrations/mcp_skill_server.py`).
Consensus: agreed / agreed_with_warnings ship; critic blockers go to the
monitor, who arbitrates warn-not-block (publish-by-default); only
catastrophic classes block via QualityGate. Audit:
`spec.motion_studio.{departments,department_consensus,monitors,blackboard}`.
Every agent carries primary + department + common skills
(`skills/registry.json`, incl. sticker-packs + department-collaboration).

## Real model, loud fallback (18 Dec 2026)
Live Instagram workflows default `CONTENT_MODEL` to
`vars.INSTAGRAM_CONTENT_MODEL || 'google/gemini-3.8-flash'` (operator-set paid
OpenRouter model; defaulting aligns with that intent, cost = a few Flash calls
per run) with `OPENROUTER_API_KEY` from secrets. Pipeline prints resolved
provider/model at start. Gateway retries the real model (backoff; larger
`max_tokens` 8192->16384 after truncation/empty/parse failure; retry without
`response_format` JSON mode if the provider rejects it; auth failures are not
retried). Any fallback to mock/deterministic is LOUD: `::warning::` in Actions,
`model_info`/`model_warnings` in the pipeline result file, actual
provider/model in archive `metadata.json` (defaults are `unknown`, never
mock), and `AgentResult.model_provider/model_name/used_mock/fallback_reason`.
Warn-not-block: mock/fallback briefs are rebuilt topic-specifically
(`quality/topic_specific.py` — no stock sentences, no Python-generator example
on unrelated topics, no fabricated reference URLs; empty references are a QA
warning) and narration/body trimming is sentence-boundary, never ellipsis.
