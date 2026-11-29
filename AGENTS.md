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
