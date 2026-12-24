# Star Schema Grain Mistakes That Double-Count Revenue

- **Category**: Data Modelling
- **Difficulty**: intermediate
- **Learning Objective**: Identify star schema grain mistakes that cause revenue to double-count and apply correct grain alignment patterns.

## Technical Explanation
In a star schema, the grain of the fact table defines the unique business process it represents; when the grain is ambiguous or incorrectly joined, mistakes that cause revenue to double-count can occur, such as joining at a grain that is too granular or aggregating across incompatible grain boundaries, which inflates metrics and leads to revenue being counted multiple times across unrelated dimension hierarchies.

## Key Concepts
- star schema grain definition
- revenue double-counting mechanism
- fact table grain alignment
- modeling mistakes that cause double count

## Official References
- [The Data Warehouse Toolkit: The Definitive Guide to Dimensional Modeling](https://www.kimballgroup.com/resources/data-warehouse-toolkit/)
- [Snowflake Documentation: Star Schema Design](https://docs.snowflake.com/en/user-guide/data-modeling-star-schema)
