# Data Lake vs Data Warehouse vs Lakehouse

- **Category**: Data Warehousing
- **Difficulty**: beginner
- **Learning Objective**: Explain the differences among a data lake, a data warehouse, and a lakehouse and when to use each for data workloads.

## Technical Explanation
A data lake ingests raw data files into low-cost object storage, allowing schema-on-read for diverse data types. A data warehouse loads cleaned, structured data into tables optimized for fast SQL queries and business intelligence. A lakehouse merges these approaches by adding transactional, ACID-compliant data management and schema enforcement directly on top of the data lake, so teams can run both data science and warehouse analytics on the same copy of data.

## Key Concepts
- data lake: stores raw, unstructured, and structured data in object storage
- data warehouse: stores processed, structured data optimized for SQL analytics
- lakehouse: combines data lake flexibility with warehouse-style data management

## Official References
- [What is a Data Lake?](https://aws.amazon.com/big-data/datalakes-and-analytics/what-is-a-data-lake/)
- [Amazon Redshift Data Warehouse](https://aws.amazon.com/redshift/)
- [Delta Lake Documentation](https://docs.delta.io/latest/index.html)
