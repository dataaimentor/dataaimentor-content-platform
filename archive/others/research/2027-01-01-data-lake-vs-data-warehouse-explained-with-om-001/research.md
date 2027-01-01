# Data lake vs data warehouse, explained with a storeroom

- **Category**: Data Engineering
- **Difficulty**: beginner
- **Learning Objective**: Understand the core differences between a data lake and a data warehouse by mapping each to a familiar storeroom analogy.

## Technical Explanation
A data lake is like a massive storeroom where you dump raw data of any format — logs, images, JSON, Parquet — without upfront structure; you apply schema when you read (schema-on-read). A data warehouse is a curated storeroom where data is cleaned, transformed, and loaded into predefined tables (schema-on-write) for fast SQL analytics. The lake favors flexibility and cost-effective storage for data science; the warehouse favors performance and governance for business intelligence. This explained storeroom metaphor helps teams decide where to land new data streams.

## Key Concepts
- data lake
- data warehouse
- storeroom analogy
- schema-on-read vs schema-on-write
- structured vs unstructured data

## Official References
- [AWS - What is a Data Lake?](https://aws.amazon.com/big-data/datalakes-and-analytics/what-is-a-data-lake/)
- [Azure - Data Lake vs Data Warehouse](https://learn.microsoft.com/en-us/azure/architecture/data-guide/scenarios/data-lake-vs-data-warehouse)
- [Google Cloud - Data Lake vs Data Warehouse](https://cloud.google.com/architecture/data-lake-vs-data-warehouse)
