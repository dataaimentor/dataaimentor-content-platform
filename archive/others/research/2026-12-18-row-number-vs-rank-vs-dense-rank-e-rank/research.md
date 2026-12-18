# ROW_NUMBER vs RANK vs DENSE_RANK

- **Category**: SQL
- **Difficulty**: intermediate
- **Learning Objective**: Differentiate the tie-handling mechanics and output sequence gaps between ROW_NUMBER, RANK, and DENSE_RANK in SQL window functions.

## Technical Explanation
In SQL analytical processing, ROW_NUMBER, RANK, and DENSE_RANK are window functions evaluated over an OVER clause containing optional PARTITION BY and mandatory ORDER BY specifications. The ROW_NUMBER function evaluates each row independently, incrementing the integer sequence sequentially so that no two rows receive the same number. When ties occur in the sorting expression, the RANK function assigns identical integer ranks to peer records and computes the subsequent rank as the current row offset plus one, introducing gaps in the sequence. Conversely, DENSE_RANK attributes matching rank values to tied rows but increments the counter by exactly one for the next distinct ordering value, preserving a dense sequence without numerical gaps.

## Key Concepts
- ROW_NUMBER assigns a unique, strictly increasing integer row number to every record within a partition, regardless of tied values.
- RANK evaluates tied ordering values by assigning them the identical rank number, then skips subsequent positions to account for ties.
- DENSE_RANK assigns the identical rank to tied values without skipping any integers, ensuring a continuous and dense numeric sequence.

## Official References
- [PostgreSQL Documentation: Window Function Calls](https://www.postgresql.org/docs/current/functions-window.html)
- [Microsoft Learn: Ranking Functions (Transact-SQL)](https://learn.microsoft.com/en-us/sql/t-sql/functions/ranking-functions-transact-sql)
