# Schema Evolution in Parquet and Delta Tables

- **Category**: Databricks
- **Difficulty**: intermediate
- **Learning Objective**: Understand how schema evolution works in Parquet and Delta Tables, including supported operations, limitations, and best practices for safe schema changes

## Technical Explanation
Schema evolution refers to the ability to modify a table's schema over time without rewriting existing data. In Parquet, schema evolution is limited: readers can handle missing columns (filled with nulls) and ignore extra columns, but columns cannot be removed, reordered, or have their types changed safely. Delta tables, built on Parquet, extend this through a transaction log that tracks schema versions. Delta supports adding new columns, changing column comments, and with mergeSchema enabled, automatically merging schemas during append/overwrite operations. Type changes are restricted (e.g., widening numeric types is allowed, narrowing is not). Delta also supports schema enforcement and schema evolution modes to prevent accidental data corruption.

## Key Concepts
- schema evolution in Parquet files
- schema evolution in Delta tables
- Delta Lake mergeSchema option
- Parquet schema compatibility rules

## Official References
- [Delta Lake Schema Evolution and Enforcement](https://docs.delta.io/latest/schema-evolution.html)
- [Databricks Delta Lake Schema Evolution Guide](https://docs.databricks.com/en/delta/delta-schema.html)
- [Apache Parquet Schema Evolution](https://parquet.apache.org/docs/concepts/schema-evolution/)
