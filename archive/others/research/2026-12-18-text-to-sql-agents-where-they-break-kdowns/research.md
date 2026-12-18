# Text-to-SQL Agents: Where They Break

- **Category**: AI Agents
- **Difficulty**: intermediate
- **Learning Objective**: Identify the primary architectural failure points in text-to-SQL agents and implement evaluation guardrails to prevent silent semantic errors.

## Technical Explanation
When deploying LLMs to translate natural language text into executable SQL, autonomous agents encounter systemic edge cases where they break during production execution. Standard failures occur when database schemas exceed context windows or contain non-descriptive naming conventions, causing agents to hallucinate non-existent foreign keys or table joins. Furthermore, text-to-SQL workflows frequently break on unstated domain rules (such as soft deletes or currency normalization) where they fail to apply required WHERE clauses, resulting in catastrophic table scans or subtly inaccurate analytical metrics.

## Key Concepts
- Schema linking degradation where text ambiguity causes agents to map to incorrect database columns
- Semantic drift scenarios where they break business logic despite producing syntactically valid SQL queries

## Official References
- [LangChain: SQL Agent Documentation](https://python.langchain.com/docs/integrations/toolkits/sql_database/)
- [BIRD-SQL: A Big Bench for Large-Scale Database Grounded Text-to-SQL Evaluation](https://bird-bench.github.io/)
