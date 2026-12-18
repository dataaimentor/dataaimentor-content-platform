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
