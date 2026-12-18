"""Growth playbook: topics, hooks, comment questions and hashtags that act on Instagram insights.

Why this exists (Instagram insights for @dataaimentor, 12 Nov - 12 Dec 2026, read via Windsor.ai):

* Reels reached about 108 accounts each on average; the 8 carousels reached about 4.
* Reels whose first line was a problem or contrarian hook ("Batch is cheaper? Think again.",
  "Raw CSV dumps crash pipelines") averaged about 168 reach, against about 96 for reels that
  opened with the topic title. Reels made by this platform had the shortest average watch
  time (about 1.7 s) because the on-screen hook was generic.
* About 90% of viewers skipped in the first 3 seconds; reels with a lower skip rate reached
  more people. The hook is what the viewer sees in those 3 seconds.
* The best reels were Data Engineering fundamentals framed as a mistake or a myth.
* Almost no one commented unless the caption asked them something.

So each topic here carries a short hook (shown first on screen and as the caption's first
line) and a question that invites a comment. Hooks avoid numeric performance claims so the
factual QA checks never block them.
"""

from __future__ import annotations

from typing import Any

# Topics added for growth. Ordered so the next posts lead with the Data Engineering
# fundamentals that reached the most people, with AI topics mixed in.
GROWTH_TOPICS: list[dict[str, str]] = [
    {"topic": "7 Hook Formulas for Data and AI Reels", "category": "AI Engineering Careers", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Open any Data or AI reel with one of seven proven hook types: unpopular opinion, bold claim, blunt confession, flipped advice, just-changed news, unusual routine, story open. Fill the blanks, shoot several openings, keep the winner.", "hook": "Your first 3 seconds decide everything.", "question": "Which hook type fits your next reel?"},
    {"topic": "SQL Execution Order Explained", "category": "SQL", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Read any query in the order the engine runs it: FROM, WHERE, GROUP BY, HAVING, SELECT, ORDER BY.", "hook": "SQL doesn't run in the order you write it.", "question": "Which clause surprised you the most?"},
    {"topic": "NULL Join Keys Silently Dropping Rows", "category": "SQL", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Spot and fix joins that lose rows because NULL never equals NULL.", "hook": "Your JOIN is silently dropping rows.", "question": "Have NULL keys ever broken one of your reports?"},
    {"topic": "Small Files Problem in Data Lakes", "category": "Data Engineering", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Compact many tiny files into fewer large ones so lake queries stop paying per-file overhead.", "hook": "Thousands of tiny files are slowing your lake.", "question": "How many files sit in your biggest table?"},
    {"topic": "Why LLMs Hallucinate on Your Company Data", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Ground answers in retrieved sources and refuse when retrieval finds nothing.", "hook": "Your chatbot isn't lying. It's guessing.", "question": "What's the wildest answer your chatbot has given?"},
    {"topic": "COUNT Star vs COUNT Column in SQL", "category": "SQL", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Know that COUNT(*) counts rows while COUNT(column) skips NULLs.", "hook": "COUNT(*) and COUNT(col) are not the same.", "question": "Did you know this before today?"},
    {"topic": "Spark Out of Memory Errors and Disk Spill", "category": "Apache Spark", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Trace Spark OOM errors to skew, wide shuffles, or collect() before adding memory.", "hook": "Spark OOM? More memory won't fix it.", "question": "What caused your last Spark OOM?"},
    {"topic": "ROW_NUMBER vs RANK vs DENSE_RANK", "category": "SQL", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Pick the right ranking function when ties exist in top-N queries.", "hook": "Used RANK? Your top 3 may have 4 rows.", "question": "Which one do you use for top-N queries?"},
    {"topic": "Text-to-SQL Agents: Where They Break", "category": "AI Agents", "pillar": "AI Engineering", "difficulty": "intermediate", "learning_objective": "Constrain text-to-SQL agents with schema context, read-only roles and query validation.", "hook": "Text-to-SQL works in demos. Then production.", "question": "Would you let an agent query your warehouse?"},
    {"topic": "Star Schema vs Snowflake Schema", "category": "Data Warehousing", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Choose between denormalized star and normalized snowflake dimensions for BI workloads.", "hook": "Star or snowflake schema? Most pick wrong.", "question": "Star or snowflake: which does your team use?"},
    {"topic": "Timezone Bugs in Data Pipelines", "category": "Data Engineering", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Store timestamps in UTC and convert only at the presentation layer.", "hook": "One timezone bug can wreck a whole report.", "question": "Have you been hit by a timezone bug?"},
    {"topic": "SQL Interview Question: Find Duplicate Rows", "category": "Data Engineering Interviews", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Find and remove duplicates with GROUP BY HAVING and ROW_NUMBER().", "hook": "The SQL question every DE interview asks.", "question": "How would you solve it? Answer below."},
    {"topic": "LLM Temperature and Top-p Explained", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Tune temperature and top-p for deterministic extraction versus creative generation.", "hook": "Same prompt, different answer. Here's why.", "question": "What temperature do you use in production?"},
    {"topic": "Data Quality Checks Every Pipeline Needs", "category": "Data Engineering", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Add row-count, null, uniqueness and freshness checks before data reaches users.", "hook": "Your pipeline passed. Your data didn't.", "question": "Which check would have saved you last month?"},
    {"topic": "PySpark repartition vs coalesce", "category": "PySpark", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Use coalesce to shrink partitions without a shuffle and repartition to rebalance.", "hook": "repartition or coalesce? One shuffles everything.", "question": "Which one do you reach for first?"},
    {"topic": "Schema Evolution in Parquet and Delta Tables", "category": "Databricks", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Add and rename columns safely with schema evolution instead of rewriting tables.", "hook": "A new column just broke your pipeline.", "question": "How do you handle upstream schema changes?"},
    {"topic": "Embeddings Explained for Data Engineers", "category": "GenAI", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "See embeddings as vectors whose distance reflects meaning, stored like any other column.", "hook": "Embeddings are just numbers. Here's why they matter.", "question": "Have you stored embeddings in a warehouse yet?"},
    {"topic": "Data Lake vs Data Warehouse vs Lakehouse", "category": "Data Warehousing", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Compare storage, schema enforcement and query engines across lakes, warehouses and lakehouses.", "hook": "Lake, warehouse, lakehouse: which one wins?", "question": "Which one does your company run on?"},
    {"topic": "Kafka Consumer Lag Explained", "category": "Data Engineering", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Measure consumer lag and scale consumers or partitions before dashboards go stale.", "hook": "Your dashboard is late. Blame consumer lag.", "question": "Do you alert on consumer lag today?"},
    {"topic": "Data Engineer to AI Engineer Career Path", "category": "AI Engineering Careers", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Map pipeline, data modeling and quality skills onto RAG and agent engineering roles.", "hook": "Data engineer? You're closer to AI than you think.", "question": "Are you planning this switch in 2027?"},
    {"topic": "Exactly-Once vs At-Least-Once Delivery", "category": "System Design", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Design idempotent consumers because most systems deliver at least once.", "hook": "Exactly-once delivery is rarer than you think.", "question": "Which guarantee does your pipeline really have?"},
    {"topic": "Nested JSON Explode and Flatten in PySpark", "category": "PySpark", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Flatten nested JSON with explode, inline and struct field selection in PySpark.", "hook": "Nested JSON breaking your Spark job?", "question": "What's the deepest JSON you've had to flatten?"},
    {"topic": "Airflow Catchup Surprises on New DAGs", "category": "Airflow", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Set start_date and catchup deliberately so a new DAG doesn't backfill hundreds of runs.", "hook": "You turned on a DAG. It ran 300 times.", "question": "Has catchup ever surprised you?"},
    {"topic": "Versioning Prompts Like Code", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Store prompts in version control with tests so changes are reviewed like code.", "hook": "Your prompt changed. Nobody noticed.", "question": "Where do your prompts live today?"},
    {"topic": "Too Many Indexes Slowing Down Writes", "category": "SQL", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Balance read speed against insert and update cost when adding indexes.", "hook": "More indexes made your inserts slower.", "question": "How many indexes does your busiest table have?"},
    {"topic": "Clickstream Pipeline System Design Question", "category": "Data Engineering Interviews", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Walk through ingestion, sessionization, storage and serving for clickstream events.", "hook": "Design a clickstream pipeline in 60 seconds.", "question": "What would you add to this design?"},
    {"topic": "Cloud Data Warehouse Cost Traps", "category": "Cloud Architecture", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Avoid idle compute, unpruned scans and forgotten schedules that inflate warehouse bills.", "hook": "Your cloud bill grows while you sleep.", "question": "What was your most expensive query mistake?"},
    {"topic": "Tumbling vs Sliding Windows in Streaming", "category": "Data Engineering", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Choose tumbling, sliding or session windows for streaming aggregations.", "hook": "Tumbling or sliding window? Your counts differ.", "question": "Which window type do you use most?"},
    {"topic": "Why Your LLM Bill Keeps Growing", "category": "LLM Engineering", "pillar": "AI Engineering", "difficulty": "beginner", "learning_objective": "Cut token spend with shorter context, caching and smaller models for simple steps.", "hook": "Why your LLM bill keeps growing.", "question": "What's your biggest LLM cost today?"},
    {"topic": "Python Logging Instead of Print in Pipelines", "category": "Python", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Replace print() with structured logging levels so pipeline failures are searchable.", "hook": "print() is not monitoring.", "question": "Be honest: print or logging?"},
    {"topic": "Polars vs Pandas for ETL Jobs", "category": "Python", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Know when Polars' lazy, multi-threaded engine beats pandas for ETL.", "hook": "Still using pandas for every ETL job?", "question": "Have you tried Polars yet?"},
    {"topic": "Natural Keys vs Surrogate Keys in Warehouses", "category": "Data Warehousing", "pillar": "Data Engineering", "difficulty": "intermediate", "learning_objective": "Use surrogate keys so source-system key changes don't break history.", "hook": "Natural keys will break your warehouse.", "question": "Surrogate or natural keys: what does your team use?"},
    {"topic": "Second Highest Salary SQL Puzzle", "category": "Data Engineering Interviews", "pillar": "Data Engineering", "difficulty": "beginner", "learning_objective": "Solve Nth-highest problems with DENSE_RANK, subqueries and LIMIT OFFSET.", "hook": "Can you solve this in one query?", "question": "Drop your query in the comments."},
]


# Seven hook types (pattern adapted 19 Dec 2026 from a public carousel by
# @therealbrianmark, Dg7hU_WlROn: premise -> 7 named hook types, each with a
# fill-in template -> pick one, film variations, keep winner -> keyword CTA.
# Structure/angle only; every template/example below is original Data+AI copy,
# no wording, claims, view counts or assets copied.)
HOOK_FORMULA_TYPES: list[dict[str, str]] = [
    {"id": "unpopular_opinion", "name": "The unpopular opinion",
     "template": "Unpopular opinion: {common_practice} is quietly {hidden_cost}.",
     "example": "Unpopular opinion: daily standups hide pipeline failures."},
    {"id": "bold_claim", "name": "The bold claim",
     "template": "{small_change} beats {expensive_default} for {outcome}.",
     "example": "One SQL window function beats a week of Python loops."},
    {"id": "blunt_confession", "name": "The blunt confession",
     "template": "I {mistake} in production. Here is what it cost.",
     "example": "I dropped the wrong table in production. Here is the fix."},
    {"id": "flip_the_advice", "name": "Flip the advice",
     "template": "Stop {standard_advice}. Do {opposite} first.",
     "example": "Stop tuning the model. Fix the data first."},
    {"id": "just_changed", "name": "The just-changed update",
     "template": "{tool} just changed {feature}. Your {workflow} is now outdated.",
     "example": "Spark just changed shuffle defaults. Your tuning is outdated."},
    {"id": "unusual_routine", "name": "The unusual routine",
     "template": "The {role} habit that catches {failure} before users do.",
     "example": "The 10-minute check that catches bad data before dashboards."},
    {"id": "story_open", "name": "The story open",
     "template": "At {time}, {alarm} fired. The cause was {surprise}.",
     "example": "At 3 AM the pipeline failed. The cause was one timezone."},
]

def hook_formula(hook_type: str) -> dict[str, str] | None:
    """Return one hook formula by id, or None."""
    key = (hook_type or "").strip().casefold()
    for entry in HOOK_FORMULA_TYPES:
        if entry["id"] == key:
            return dict(entry)
    return None

# Hooks for topics already in the curated bank that have not been posted yet.
BANK_HOOKS: dict[str, dict[str, str]] = {
    "Function Calling Schema Design for Fewer Tool Errors": {"hook": "Your agent picks the wrong tool. Fix the schema.", "question": "Which tool does your agent misuse most?"},
    "Fine-Tuning vs RAG vs Prompt Engineering Decision Tree": {"hook": "Fine-tune, RAG or prompt? Most teams pick wrong.", "question": "Which one did your team choose?"},
    "Metadata Filtering in Vector Databases": {"hook": "Your vector search can leak other tenants' data.", "question": "Do you filter before or after the search?"},
    "Multi-Agent Handoffs with Shared State Contracts": {"hook": "Your agents lose context at every handoff.", "question": "How do your agents share state?"},
    "Quantization Basics: FP16 vs INT8 vs 4-Bit GGUF": {"hook": "Run a big model on a small GPU.", "question": "What's the biggest model you've run locally?"},
    "Guardrails: Deterministic Checks Before LLM Judges": {"hook": "Don't use an LLM judge for a regex job.", "question": "What do you check before calling a judge model?"},
    "MCP Server Security: Sandboxing Local Tool Execution": {"hook": "Your MCP server can read your whole disk.", "question": "Do you sandbox your MCP tools?"},
    "LLM Tokenization Pitfalls with Numbers and Code": {"hook": "Why can't an LLM count the r's in strawberry?", "question": "What simple task has an LLM failed for you?"},
    "Human-in-the-Loop Approval Gates for AI Actions": {"hook": "Never let an agent hit send on its own.", "question": "Which actions should always need a human?"},
    "Designing Observability for Agentic Systems": {"hook": "Your agent failed. Can you tell why?", "question": "What do you log for every agent run?"},
    "AI Engineering Careers: Building Verifiable Portfolio Projects": {"hook": "Your AI portfolio has a notebook problem.", "question": "What's the best project in your portfolio?"},
    "GraphRAG vs Vector RAG for Multi-Hop Questions": {"hook": "Vector RAG can't connect the dots.", "question": "Have you tried GraphRAG yet?"},
    "Streaming Server-Sent Events (SSE) for AI UX": {"hook": "Why chatbots type their answers word by word.", "question": "Do you stream responses in your app?"},
    "Embedding Model Drift and Re-Indexing Pipelines": {"hook": "Upgraded your embedding model? Your index broke.", "question": "How do you re-index after a model change?"},
    "Testing LLM Applications with Deterministic Mocks": {"hook": "Your CI shouldn't pay for LLM calls.", "question": "How do you test LLM code today?"},
    "Rate-Limit Backoff and Provider Fallback Design": {"hook": "Hit a 429? Don't just retry.", "question": "What's your fallback when a provider goes down?"},
    "AI Agents Memory: Episodic vs Semantic State": {"hook": "Your agent forgets everything after each chat.", "question": "What should an agent remember about you?"},
    "Evaluating Code-Generating Agents with AST and Tests": {"hook": "AI wrote the code. Who tests it?", "question": "Do you review AI-written code line by line?"},
    "AI Engineering Careers: Data Foundations Before Agents": {"hook": "Bad data makes every AI agent fail.", "question": "Is your data ready for agents?"},
}

CATEGORY_HASHTAGS: dict[str, list[str]] = {
    "Python": ["#python", "#pythonprogramming"],
    "SQL": ["#sql", "#sqlinterview"],
    "PySpark": ["#pyspark", "#apachespark"],
    "Apache Spark": ["#apachespark", "#bigdata"],
    "Databricks": ["#databricks", "#deltalake"],
    "Snowflake": ["#snowflake", "#datawarehouse"],
    "Microsoft Fabric": ["#microsoftfabric", "#azure"],
    "Azure": ["#azure", "#azuredataengineer"],
    "Google Cloud Platform": ["#gcp", "#googlecloud"],
    "BigQuery": ["#bigquery", "#gcp"],
    "Airflow": ["#apacheairflow", "#dataorchestration"],
    "Data Warehousing": ["#datawarehouse", "#datamodeling"],
    "ETL and ELT": ["#etl", "#datapipeline"],
    "Data Engineering": ["#datapipeline", "#bigdata"],
    "System Design": ["#systemdesign", "#softwarearchitecture"],
    "Cloud Architecture": ["#cloudcomputing", "#finops"],
    "Data Engineering Interviews": ["#dataengineerinterview", "#sqlinterview"],
    "GenAI": ["#genai", "#generativeai"],
    "RAG": ["#rag", "#genai"],
    "Vector Databases": ["#vectordatabase", "#rag"],
    "AI Agents": ["#aiagents", "#agenticai"],
    "MCP": ["#mcp", "#aiagents"],
    "LLM Engineering": ["#llm", "#genai"],
    "Agentic Workflows": ["#agenticai", "#aiagents"],
    "AI Automation": ["#aiautomation", "#agenticai"],
    "AI Engineering Careers": ["#aicareers", "#techcareers"],
}

_GROWTH_BY_TOPIC = {t["topic"].casefold(): t for t in GROWTH_TOPICS}
_BANK_BY_TOPIC = {k.casefold(): v for k, v in BANK_HOOKS.items()}


def playbook_entry(topic: str) -> dict[str, str] | None:
    """Return the hook and question for a topic, or None when the playbook has none."""
    key = (topic or "").strip().casefold()
    entry = _GROWTH_BY_TOPIC.get(key) or _BANK_BY_TOPIC.get(key)
    return dict(entry) if entry else None


def apply_curated_hook(topic: str, strategy: dict[str, Any] | None) -> dict[str, Any]:
    """Put the playbook hook in the strategy so the reel opens on it.

    Topics without a playbook entry keep the hook the strategy agent wrote.
    """
    strategy = dict(strategy or {})
    entry = playbook_entry(topic)
    if entry and entry.get("hook"):
        strategy["hook"] = entry["hook"]
        strategy["comment_question"] = entry.get("question", "")
    return strategy


def hashtags_for(category: str, pillar: str = "") -> list[str]:
    """Return a short, topic-specific hashtag set (category tags first)."""
    pillar_tag = "#aiengineering" if pillar == "AI Engineering" or category in {
        "GenAI", "RAG", "Vector Databases", "AI Agents", "MCP", "LLM Engineering",
        "Agentic Workflows", "AI Automation", "AI Engineering Careers",
    } else "#dataengineering"
    tags = [*CATEGORY_HASHTAGS.get(category, []), pillar_tag, "#dataaimentor"]
    # Competitor deep-dive: short captions, <=5 hashtags.
    return list(dict.fromkeys(tags))[:5]
