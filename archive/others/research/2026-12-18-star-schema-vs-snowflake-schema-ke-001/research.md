# Star Schema vs Snowflake Schema

- **Category**: Data Warehousing
- **Difficulty**: intermediate
- **Learning Objective**: Understand the structural, performance, and maintenance trade-offs between star schema and snowflake schema designs in modern analytical data warehouses.

## Technical Explanation
In dimensional modeling, both the star schema and the snowflake schema organize analytical data into centralized fact tables containing numerical metrics, surrounded by descriptive dimension tables. In a star schema, each dimension table is completely denormalized, meaning attributes at all hierarchical levels (such as item, category, and department) reside in a single table with foreign keys directly linking to the fact table. In contrast, a snowflake schema normalizes dimensions by breaking hierarchical relationships into separate lookup tables, creating a multi-tiered structure that branches out like a snowflake. While a snowflake schema reduces data duplication and simplifies maintenance for slowly changing attributes across shared dimensions, it requires database engines to execute multi-hop joins across normalized tables. Conversely, the star schema remains the default industry recommendation for business intelligence workloads because it simplifies SQL queries, minimizes join complexity, and performs exceptionally well on modern columnar warehouses where compression mitigates disk bloat.

## Key Concepts
- Star schema denormalization: Fact tables connect directly to single-level, denormalized dimension tables, optimizing for read simplicity and fast join performance.
- Snowflake schema normalization: Dimension tables are decomposed into normalized hierarchies (3NF), minimizing data redundancy and update anomalies at the expense of query complexity.
- Columnar architecture impact: Cloud data warehouses leverage compression and columnar projection, which significantly reduces the storage advantage historically offered by a snowflake schema.

## Official References
- [Kimball Group - Fundamental Dimensional Modeling Techniques](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/)
- [AWS Redshift Best Practices for Designing Tables](https://docs.aws.amazon.com/redshift/latest/dg/c_best-practices-star-snowflakes.html)
