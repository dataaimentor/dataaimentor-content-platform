"""Curated technical topic discovery with deduplication filtering."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from content_platform.intelligence.growth_playbook import GROWTH_TOPICS
from content_platform.intelligence.topic_deduplication import TopicDeduplicator

# 64 distinct, practical Data Engineering & AI Engineering topics
CURATED_TOPIC_BANK: list[dict[str, str]] = [
    # Data Engineering (32)
    {"topic": "Python Generators vs Lists for Streaming ETL", "category": "Python", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Stream large datasets with constant memory using Python yield generators."},
    {"topic": "SQL QUALIFY Clause for Clean Window Filtering", "category": "SQL", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Filter window function results directly using QUALIFY without nested CTEs."},
    {"topic": "PySpark Broadcast Joins vs Shuffle Joins", "category": "PySpark", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Eliminate expensive shuffles by broadcasting small lookup tables in PySpark."},
    {"topic": "Apache Spark Adaptive Query Execution Explained", "category": "Apache Spark", "pillar": "Data Engineering", "difficulty": "advanced", "learning_objective": "Understand how Spark AQE dynamically coalesces partitions and handles skew."},
    {"topic": "Delta Lake Liquid Clustering vs Partitioning", "category": "Delta Lake", "pillar": "Data Engineering", "difficulty": "advanced", "learning_objective": "Replace rigid partitioning and Z-ordering with Delta Liquid Clustering."},
    {"topic": "dbt Snapshots vs Incremental Models for SCDs", "category": "dbt", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Track slowly changing dimensions with dbt snapshots instead of hand-rolled MERGE logic."},
    {"topic": "Apache Iceberg vs Delta Lake: Open Table Formats", "category": "Apache Iceberg", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Compare Iceberg and Delta Lake metadata, partition evolution, and engine support."},
    {"topic": "DuckDB Partitioning vs Clustering for Local Analytics", "category": "DuckDB", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Cut files scanned in DuckDB by combining hive partitioning with sorted Parquet."},
    {"topic": "Airflow Dynamic Task Mapping for Fan-Out Pipelines", "category": "Airflow", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Generate parallel Airflow tasks dynamically at runtime using expand()."},
    {"topic": "Idempotent Pipeline Design with MERGE Upserts", "category": "ETL and ELT", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Make batch data pipelines safe to re-run without creating duplicate rows."},
    {"topic": "SCD Type 2 Implementation Patterns in SQL", "category": "Data Warehousing", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Track historical dimension changes accurately with effective_from and effective_to."},
    {"topic": "Handling Late-Arriving Data in Event Pipelines", "category": "Data Engineering", "pillar": "Data Engineering", "difficulty": "advanced", "learning_objective": "Use event-time watermarks and reprocessing windows for late events."},
    {"topic": "Parquet Row Groups and Predicate Pushdown", "category": "Data Engineering", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Speed up analytical reads by sizing Parquet row groups for predicate pushdown."},
    {"topic": "Python Pydantic Validation at Ingestion Boundaries", "category": "Python", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Catch malformed upstream records early using strict Pydantic schemas."},
    {"topic": "SQL Indexing: B-Tree vs Covering Indexes", "category": "SQL", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Avoid extra heap lookups by including queried columns in covering indexes."},
    {"topic": "Airflow vs Dagster for ELT Orchestration", "category": "Airflow", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Choose between Airflow task graphs and Dagster asset graphs for ELT."},
    {"topic": "Kafka Dead-Letter Topics for Resilient Ingestion", "category": "Kafka", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Isolate poison-pill messages using Kafka dead-letter topics and retry limits."},
    {"topic": "Delta Lake Time Travel and Vacuum Retention", "category": "Delta Lake", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Query historical table snapshots and configure safe VACUUM retention."},
    {"topic": "PySpark UDFs vs Native Spark SQL Functions", "category": "PySpark", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Avoid Python serialization overhead by preferring built-in Spark SQL expressions."},
    {"topic": "Medallion Architecture: Bronze, Silver, Gold Boundaries", "category": "Data Warehousing", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Define clear data quality contracts across Bronze, Silver, and Gold layers."},
    {"topic": "Data Contracts Between Producers and Consumers", "category": "Data Engineering", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Prevent breaking schema changes using versioned data contracts in CI."},
    {"topic": "Change Data Capture with Debezium and Kafka", "category": "ETL and ELT", "pillar": "Data Engineering", "difficulty": "advanced", "learning_objective": "Stream row-level database changes from transaction logs without polling."},
    {"topic": "SQL CTEs vs Temporary Tables for Query Readability", "category": "SQL", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Know when CTEs inline vs when materializing a temp table avoids recomputation."},
    {"topic": "Star Schema Grain Mistakes That Double-Count Revenue", "category": "Data Modelling", "pillar": "Data Engineering", "difficulty": "advanced", "learning_objective": "Declare fact-table grain first so joins never fan out and double-count measures."},
    {"topic": "Airflow Deferrable Operators to Free Worker Slots", "category": "Airflow", "pillar": "Data Engineering", "difficulty": "advanced", "learning_objective": "Use asyncio triggerers so long-running sensors do not block worker slots."},
    {"topic": "Python Context Managers for Safe Resource Cleanup", "category": "Python", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Guarantee file and connection closure using the with statement and contextlib."},
    {"topic": "Designing Partition Keys to Prevent Data Skew", "category": "System Design", "pillar": "Data Engineering", "difficulty": "advanced", "learning_objective": "Identify hot keys and apply salting or composite keys to balance partitions."},
    {"topic": "Data Engineering Interview: Designing a Deduplication Job", "category": "Data Engineering Interviews", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Compare ROW_NUMBER(), DISTINCT ON, and Bloom filters in interview scenarios."},
    {"topic": "Apache Iceberg Hidden Partitioning Explained", "category": "Data Warehousing", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Query Iceberg tables by timestamp without needing redundant partition columns."},
    {"topic": "Backfilling Partitioned Pipelines Safely", "category": "ETL and ELT", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Run historical backfills with concurrency limits and partition overwrites."},
    {"topic": "Cloud Architecture: Object Storage vs Block Storage", "category": "Cloud Architecture", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Understand throughput, latency, and cost trade-offs between S3/R2 and EBS."},
    {"topic": "Data Engineering Interview: Batch vs Micro-Batch vs Streaming", "category": "Data Engineering Interviews", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Justify latency SLAs and operational complexity in architecture interviews."},
    # AI Engineering (32)
    {"topic": "Model Context Protocol (MCP) Tools vs Resources", "category": "MCP", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Distinguish executable MCP tools from read-only context resources."},
    {"topic": "Hybrid Search in RAG: BM25 Plus Vector Similarity", "category": "RAG", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Combine lexical keyword matching with dense embeddings using Reciprocal Rank Fusion."},
    {"topic": "Structured Outputs with JSON Schema for Reliable Agents", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Enforce deterministic JSON schemas instead of fragile regex parsing on LLM outputs."},
    {"topic": "ReAct Agent Loop: Thought, Action, Observation", "category": "AI Agents", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Trace how tool-calling agents reason, invoke tools, and recover from errors."},
    {"topic": "Chunking Strategies for Technical Documentation RAG", "category": "RAG", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Use heading-aware and semantic chunking to preserve code and context boundaries."},
    {"topic": "HNSW vs IVF Flat Indexing in Vector Databases", "category": "Vector Databases", "pillar": "AI Engineering", "difficulty": "advanced", "learning_objective": "Balance recall, query latency, and memory footprint in vector index selection."},
    {"topic": "Evaluating RAG Pipelines with Faithfulness and Recall", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Separate retrieval recall metrics from generator faithfulness checks."},
    {"topic": "Agentic Workflows: Deterministic Router vs Autonomous Planner", "category": "Agentic Workflows", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Know when to use fixed state-machine routing instead of open-ended planning."},
    {"topic": "Preventing Prompt Injection in Tool-Calling Agents", "category": "AI Agents", "pillar": "AI Engineering", "difficulty": "advanced", "learning_objective": "Enforce least-privilege tool permissions and separate untrusted data from instructions."},
    {"topic": "Semantic Caching to Cut LLM Latency and Token Spend", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Cache embedding-similar queries with strict TTLs and similarity thresholds."},
    {"topic": "Reranking Retrieved Chunks with Cross-Encoders", "category": "RAG", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Improve top-k precision by rescoring bi-encoder candidates with a cross-encoder."},
    {"topic": "Context Window Management and Compaction Patterns", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Prevent context rot in long agent runs using structured summarization."},
    {"topic": "Building Idempotent AI Automation Pipelines", "category": "AI Automation", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Use task IDs and state checkpoints so AI jobs can resume safely after failures."},
    {"topic": "Function Calling Schema Design for Fewer Tool Errors", "category": "AI Agents", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Write concise parameter descriptions and enums that reduce invalid tool calls."},
    {"topic": "Fine-Tuning vs RAG vs Prompt Engineering Decision Tree", "category": "GenAI", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Choose RAG for fresh knowledge and fine-tuning for style or domain format."},
    {"topic": "Metadata Filtering in Vector Databases", "category": "Vector Databases", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Scope vector search by tenant, date, or category before similarity scoring."},
    {"topic": "Multi-Agent Handoffs with Shared State Contracts", "category": "Agentic Workflows", "pillar": "AI Engineering", "difficulty": "advanced", "learning_objective": "Pass validated JSON artifacts between agents instead of raw chat transcripts."},
    {"topic": "Quantization Basics: FP16 vs INT8 vs 4-Bit GGUF", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Run local open-weight models efficiently by understanding quantization trade-offs."},
    {"topic": "Guardrails: Deterministic Checks Before LLM Judges", "category": "GenAI", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Run fast regex, AST, and schema checks before invoking expensive model judges."},
    {"topic": "MCP Server Security: Sandboxing Local Tool Execution", "category": "MCP", "pillar": "AI Engineering", "difficulty": "advanced", "learning_objective": "Restrict filesystem and shell scopes when exposing local tools over MCP."},
    {"topic": "LLM Tokenization Pitfalls with Numbers and Code", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Understand why subword tokenizers struggle with character counting and arithmetic."},
    {"topic": "Human-in-the-Loop Approval Gates for AI Actions", "category": "AI Automation", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Require explicit human approval before external writes, deletes, or publishing."},
    {"topic": "Designing Observability for Agentic Systems", "category": "System Design", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Log trace IDs, tool latencies, token counts, and fallback triggers."},
    {"topic": "AI Engineering Careers: Building Verifiable Portfolio Projects", "category": "AI Engineering Careers", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Demonstrate evaluation harnesses, tests, and failure handling over toy notebooks."},
    {"topic": "GraphRAG vs Vector RAG for Multi-Hop Questions", "category": "RAG", "pillar": "AI Engineering", "difficulty": "advanced", "learning_objective": "Use entity-relationship graphs when answers span disconnected documents."},
    {"topic": "Streaming Server-Sent Events (SSE) for AI UX", "category": "GenAI", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Stream incremental tokens cleanly with proper timeout and disconnect handling."},
    {"topic": "Embedding Model Drift and Re-Indexing Pipelines", "category": "Vector Databases", "pillar": "AI Engineering", "difficulty": "advanced", "learning_objective": "Version vector collections so embedding model upgrades never mix incompatible spaces."},
    {"topic": "Testing LLM Applications with Deterministic Mocks", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Keep CI fast and free by mocking provider adapters while testing schemas."},
    {"topic": "Rate-Limit Backoff and Provider Fallback Design", "category": "System Design", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Handle HTTP 429s gracefully with explicit non-paid fallback chains."},
    {"topic": "AI Agents Memory: Episodic vs Semantic State", "category": "AI Agents", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Separate short-term task state from long-term curated knowledge stores."},
    {"topic": "Evaluating Code-Generating Agents with AST and Tests", "category": "Agentic Workflows", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Verify generated code with syntax parsing and unit test execution."},
    {"topic": "AI Engineering Careers: Data Foundations Before Agents", "category": "AI Engineering Careers", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Understand why clean data pipelines and schemas determine AI reliability."},
]


_TOPIC_KEYS = ("topic", "category", "pillar", "difficulty", "learning_objective")

# Growth topics come first so the next posts lead with the themes that reached the most
# people on Instagram (see growth_playbook.py). The original bank follows.
TOPIC_BANK: list[dict[str, str]] = [
    {k: t[k] for k in _TOPIC_KEYS} for t in GROWTH_TOPICS
] + CURATED_TOPIC_BANK


class TopicDiscovery:
    """Selects fresh, non-duplicate topics balanced across Data & AI Engineering."""

    def __init__(self, deduplicator: TopicDeduplicator | None = None) -> None:
        self.dedup = deduplicator or TopicDeduplicator()

    def discover_topics(
        self,
        existing_items: list[dict[str, Any]],
        limit: int = 10,
        pillar: str | None = None,
        exclude_topics: list[str] | None = None,
    ) -> list[dict[str, str]]:
        """Return up to `limit` non-duplicate candidate topics.

        `exclude_topics` are treated as already used (similarity dedup
        included) — e.g. topics whose keyword/PDF is already registered
        within cooldown, or topics claimed by a parallel slot.
        """
        results: list[dict[str, str]] = []
        seen = list(existing_items) + [
            {"topic": t} for t in (exclude_topics or []) if str(t).strip()]

        for candidate in TOPIC_BANK:
            if pillar and candidate["pillar"] != pillar:
                continue
            check = self.dedup.check(
                candidate["topic"],
                candidate["learning_objective"],
                seen,
            )
            if not check.is_duplicate:
                results.append(dict(candidate))
                seen.append(candidate)
                if len(results) >= limit:
                    break
        return results

    def next_topic(
        self,
        existing_items: list[dict[str, Any]],
        pillar: str | None = None,
        cooldown_days: int = 30,
        offset: int = 0,
        exclude_topics: list[str] | None = None,
    ) -> dict[str, str] | None:
        """Return the next topic to post, so a daily run never stops for lack of topics.

        A fresh, non-duplicate topic is preferred. When the bank is used up, the topic last
        posted longest ago is reused, preferring one older than ``cooldown_days``.

        `offset` is the per-slot parallel-run guard (21 Dec review:
        CLICKSTREAM x2 when standard+song ran in parallel and both
        deterministically picked candidate[0] from identical registry
        state). Standard slot uses offset=0, song slot offset=1, so
        simultaneous runs diverge with no shared-state race. Sequential
        runs waste nothing: if the morning topic is already archived,
        the song slot takes candidate[1] and candidate[0] is simply
        picked by the next standard run — order swaps, none skipped.
        """
        offset = max(0, int(offset))
        fresh = self.discover_topics(
            existing_items, limit=offset + 25, pillar=pillar,
            exclude_topics=exclude_topics)
        if fresh:
            # 24 Dec 2026 review: no two reels from the same topic family
            # within FAMILY_COOLDOWN_DAYS (formats came up 5 times in 4 days).
            # Never blocks the slot: if every candidate clashes, use them all.
            recent = recent_families(existing_items)
            spaced = [t for t in fresh if not (topic_families(t["topic"]) & recent)]
            pool = spaced or fresh
            return pool[min(offset, len(pool) - 1)]

        last_used: dict[str, datetime] = {}
        for item in existing_items:
            key = str(item.get("topic", "")).strip().casefold()
            stamp = _parse_time(item.get("created_at"))
            if key and stamp and (key not in last_used or stamp > last_used[key]):
                last_used[key] = stamp

        excluded = {str(t).strip().casefold()
                    for t in (exclude_topics or []) if str(t).strip()}
        candidates = [t for t in TOPIC_BANK
                      if (not pillar or t["pillar"] == pillar)
                      and t["topic"].casefold() not in excluded]
        if not candidates:
            return None
        oldest = datetime.min.replace(tzinfo=timezone.utc)
        candidates.sort(key=lambda t: last_used.get(t["topic"].casefold(), oldest))
        cutoff = datetime.now(timezone.utc) - timedelta(days=cooldown_days)
        rested = [t for t in candidates if last_used.get(t["topic"].casefold(), oldest) <= cutoff]
        pool = rested or candidates
        return dict(pool[min(offset, len(pool) - 1)])


FAMILY_COOLDOWN_DAYS = 7

# Topic families that kept repeating (24 Dec 2026 review). A topic belongs to
# every family whose keywords it contains.
TOPIC_FAMILIES: dict[str, tuple[str, ...]] = {
    "file_formats": ("csv", "json", "jsonl", "parquet", "avro", "orc", "file format",
                     "data format", "serialization"),
    "schema": ("schema", "data contract", "contracts", "validation"),
    "partitioning": ("partition", "clustering", "small files", "compaction"),
    "table_formats": ("iceberg", "delta lake", "hudi", "lakehouse", "table format"),
    "spark_tuning": ("spark oom", "skew", "shuffle", "broadcast join", "spill"),
    "orchestration": ("airflow", "dagster", "dag ", "orchestration"),
    "streaming": ("kafka", "streaming", "watermark", "exactly-once", "window"),
    "sql_ranking": ("rank", "row_number", "dense_rank", "second highest"),
    "llm_cost": ("token", "llm bill", "llm cost"),
}


def topic_families(topic: str) -> set[str]:
    text = f" {str(topic).casefold()} "
    return {name for name, words in TOPIC_FAMILIES.items()
            if any(w in text for w in words)}


def recent_families(existing_items: list[dict[str, Any]],
                    days: int = FAMILY_COOLDOWN_DAYS,
                    now: datetime | None = None) -> set[str]:
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    out: set[str] = set()
    for item in existing_items:
        stamp = _parse_time(item.get("created_at"))
        if stamp and stamp >= cutoff:
            out |= topic_families(str(item.get("topic", "")))
    return out


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)
