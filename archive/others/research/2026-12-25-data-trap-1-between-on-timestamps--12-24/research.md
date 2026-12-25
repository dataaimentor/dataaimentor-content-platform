# Data Trap #1: BETWEEN on timestamps

- **Category**: SQL
- **Difficulty**: intermediate
- **Learning Objective**: Understand how the BETWEEN operator behaves with timestamp data and avoid common pitfalls that cause data loss.

## Technical Explanation
The BETWEEN trap on timestamps creates a 1-to-1 range between that can cause data loss when the operator is applied to timestamp values, because it treats the boundaries inclusively and may misinterpret fractional seconds or time zone offsets.

## Key Concepts
- BETWEEN operator on timestamps creates a 1-to-1 range trap
- timestamp data type handling in date range queries
- 1-to-1 range misunderstanding leads to data loss
- timestamps in WHERE clause with BETWEEN

## Official References
- [PostgreSQL BETWEEN Operator Documentation](https://www.postgresql.org/docs/current/operators.html)
