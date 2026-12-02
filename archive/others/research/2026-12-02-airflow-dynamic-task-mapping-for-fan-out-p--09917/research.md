# Airflow dynamic task mapping for fan-out pipelines

- **Category**: Python
- **Difficulty**: intermediate
- **Learning Objective**: Understand how Airflow dynamic task mapping for fan-out pipelines works in production pipelines and when to apply it.

## Technical Explanation
Python generators produce items lazily one at a time using the yield keyword, avoiding full materialization in memory. Unlike lists, a generator cannot be indexed or iterated twice without recreating it.

## Key Concepts
- Lazy evaluation with yield
- Constant memory footprint per item
- Single-pass iterator exhaustion

## Official References
- [Python Glossary - Generator](https://docs.python.org/3/glossary.html#term-generator)
