# Second Highest Salary SQL Puzzle

- **Category**: Data Engineering Interviews
- **Difficulty**: intermediate
- **Learning Objective**: Understand multiple SQL patterns to reliably retrieve the second highest salary while handling duplicates and NULLs.

## Technical Explanation
The Second Highest Salary SQL Puzzle asks for a query that returns the second highest distinct salary from an employee table. Common solutions include a correlated subquery with MAX and NOT IN, a LIMIT/OFFSET clause ordered by salary DESC, and modern window functions such as ROW_NUMBER() or DENSE_RANK() over a partitioned ORDER BY salary DESC. Each method must correctly handle duplicate salary values and possible NULL entries; otherwise the result may return the highest salary again or an empty set. The puzzle tests knowledge of set‑based logic, ordering guarantees, and the differences between vendor‑specific syntax (e.g., LIMIT in MySQL/PostgreSQL vs. FETCH FIRST in Oracle/SQL Server).

## Key Concepts
- second highest salary
- sql puzzle
- window functions for ranking
- subquery vs CTE approaches

## Official References
- [LeetCode 176. Second Highest Salary](https://leetcode.com/problems/second-highest-salary/)
- [PostgreSQL Documentation – Window Functions](https://www.postgresql.org/docs/current/tutorial-window.html)
- [MySQL 8.0 Reference Manual – LIMIT Clause](https://dev.mysql.com/doc/refman/8.0/en/limit.html)
