# Natural Keys vs Surrogate Keys in Warehouses

- **Category**: Data Warehousing
- **Difficulty**: intermediate
- **Learning Objective**: Understand when to choose natural keys versus surrogate keys in a data warehouse and the trade‑offs for integrity, performance, and maintainability.

## Technical Explanation
In data warehouses, a natural key is a business‑meaningful attribute (e.g., an email address or product code) that uniquely identifies a row, while a surrogate key is an artificial, system‑generated identifier such as an integer sequence or UUID. Natural keys can simplify traceability to source systems but risk instability when business rules change, causing costly cascade updates across fact tables. Surrogate keys provide immutable, compact identifiers that improve join performance and simplify slowly changing dimension (SCD) management, at the cost of an extra lookup to map back to the natural key. Choosing between them depends on key volatility, source system reliability, and the warehouse’s performance requirements.

## Key Concepts
- natural keys
- surrogate keys
- warehouse key design
- key stability
- join performance

## Official References
- [The Data Warehouse Toolkit: The Definitive Guide to Dimensional Modeling](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/)
- [Surrogate Keys in Azure Synapse Analytics](https://learn.microsoft.com/en-us/azure/synapse-analytics/sql-data-warehouse/sql-data-warehouse-tables-surrogate-key)
- [Using Surrogate Keys in Snowflake](https://docs.snowflake.com/en/user-guide/tables-surrogate-keys)
