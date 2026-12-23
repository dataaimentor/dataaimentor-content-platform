# dbt Snapshots vs Incremental Models for SCDs

- **Category**: dbt
- **Difficulty**: intermediate
- **Learning Objective**: Understand when to use dbt snapshots versus incremental models to implement slowly changing dimensions (SCDs).

## Technical Explanation
In dbt, snapshots capture point‑in‑time state of rows and are ideal for slowly changing dimensions (SCDs) where the source data changes infrequently, while incremental models process new or updated rows on each run, allowing fine‑grained control over SCD logic using merge statements; choosing between snapshots and incremental models depends on data volume, update frequency, and desired maintainability of SCD transformations.

## Key Concepts
- dbt snapshots for slowly changing dimensions (SCDs)
- incremental models for SCD type 2 implementations

## Official References
- [Snapshots](https://docs.getdbt.com/docs/building-a-dbt-project/snapshots)
- [Incremental Models](https://docs.getdbt.com/docs/building-a-dbt-project/incremental-models)
