# Agent Architecture

All agents communicate through structured task records (`schemas/agent_task.schema.json`) managed by `TaskManager` and executed sequentially by `Orchestrator`. Each agent has an independent model alias, primary model, dedicated fallback, timeout, and retry configuration. Model selection is not shared between agents.

## Agents and independent models

1. **`research_agent` (`ResearchAgent`)**
   - **Purpose**: Produces evidence-backed research briefs (`schemas/research_brief.schema.json`).
   - **Model**: Qwen3 235B A22B (Apache-2.0); dedicated fallback DeepSeek V3.1 (MIT).
   - **Controls**: `enabled`, `model_alias`, `timeout_seconds`, `max_retries` in `config/agent_config.json`.

2. **`content_strategy_agent` (`ContentStrategyAgent`)**
   - **Purpose**: Selects format, archetype, hook, target audience, and companion formats from a research brief.
   - **Model**: Devstral 2 2512 (Apache-2.0); dedicated fallback Mistral Small 3.1 24B (Apache-2.0).

3. **`technical_qa_agent` (`TechnicalQAAgent`)**
   - **Purpose**: Independently evaluates technical correctness, educational clarity, evidence quality, and critical blockers.
   - **Model**: GPT-OSS 120B (Apache-2.0); dedicated fallback DeepSeek R1 0528 (MIT).
   - **Blocking**: Returns `BLOCKED` when critical blockers exist or the model rejects the artifact. A fallback or deterministic QA result cannot authorize publishing.

4. **`reliability_agent` (`ReliabilityAgent`)**
   - **Purpose**: Evaluates `ModelHealthTracker` telemetry and recommends safe non-paid fallbacks.
   - **Model**: GPT-OSS 20B (Apache-2.0); dedicated fallback Qwen3 4B (Apache-2.0).

## Credential

Production GitHub Actions generation jobs require the repository secret `OPENROUTER_API_KEY`. The credential is shared at the provider boundary; each agent's model identity and fallback remain independent.

## Task Lifecycle States

`CREATED` → `QUEUED` → `RUNNING` → `COMPLETED` | `FAILED` | `BLOCKED` | `NEEDS_REVIEW`
