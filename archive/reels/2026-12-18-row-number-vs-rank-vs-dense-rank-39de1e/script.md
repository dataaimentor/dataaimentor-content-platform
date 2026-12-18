# ROW_NUMBER vs RANK vs DENSE_RANK

**Hook:** Used RANK? Your top 3 may have 4 rows.

## Scene 1: Used RANK? Your top 3 may have 4 rows. (hook)
ROW_NUMBER vs RANK vs DENSE_RANK

**Narration:** Used RANK? Your top 3 may have 4 rows.

## Scene 2: Core Mechanics (concept)
SQL window ranking functions provide distinct evaluation strategies when sorting rows across partitions.

**Narration:** Here's what you need to know. SQL window ranking functions provide distinct evaluation strategies when sorting rows across partitions. The ROW_NUMBER function calculates an incremental row number from 1 to N, guaranteeing no duplicate values within a partition even when order keys tie.

## Scene 3: Practical Example (code)
For tied scores of 90 (Bob and Charlie), ROW_NUMBER assigns distinct values 2 and 3; RANK assigns 2 and 2, skipping 3 so David…

```sql
WITH scores AS (
  SELECT 'Alice' AS student, 95 AS score UNION ALL
  SELECT 'Bob', 90 UNION ALL
  SELECT 'Charlie', 90 UNION ALL
  SELECT 'David', 85
)
SELECT
  student,
  score,
  ROW_NUMBER() OVER (ORDER BY score DESC) AS rn,
  RANK()       OVER (ORDER BY score DESC) AS rnk,
  DENSE_RANK() OVER (ORDER BY score DESC) AS drnk
```

**Narration:** Here is how it looks in practice. For tied scores of 90 (Bob and Charlie), ROW_NUMBER assigns distinct values 2 and 3; RANK assigns 2 and 2, skipping 3 so David gets 4; and DENSE_RANK assigns 2 and 2, advancing David to 3 without skipping integers.

## Scene 4: Avoid This Mistake (takeaway)
Using RANK() instead of ROW_NUMBER() when filtering for deduplication (e.g., WHERE rnk = 1), which retains duplicate rows if multiple records tie for first…

**Narration:** Watch out for this pitfall: Using RANK() instead of ROW_NUMBER() when filtering for deduplication (for example, WHERE rnk = 1), which retains duplicate rows if multiple records tie for first place.

## Scene 5: Comment SQL for the PDF (cta)
Comment SQL and get the free 20-page SQL for Data Engineers PDF in your DMs.

**Narration:** Comment SQL and I'll DM you the free twenty-page guide. Follow for more.
