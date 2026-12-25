# Data Trap #1: BETWEEN on timestamps

**Hook:** This query loses a day of sales

## Scene 1: This query loses a day of sales (hook)


**Narration:** This query looks correct. It quietly drops almost a whole day of sales. Most people miss it in interviews.

## Scene 2: Find the bug (code)


```python
SELECT SUM(amount)
FROM orders
WHERE order_ts BETWEEN
  '2026-12-01' AND '2026-12-31';
```

**Narration:** December sales total. BETWEEN feels safe here. Pause and find the bug.

## Scene 3: '2026-12-31' means midnight (compare)


**Narration:** order_ts is a timestamp, so that date becomes midnight. Every order after midnight on the 31st is cut.

## Scene 4: Same table, two answers (stat)


**Narration:** I ran both queries on the same table. The real total is 35. The query returned 15.

## Scene 5: The fix: a half-open range (code)


```python
WHERE order_ts >= '2026-12-01'
  AND order_ts <  '2027-01-01';
```

**Narration:** Use a half-open range. Greater than or equal to the start, and strictly less than the next month.

## Scene 6: Never BETWEEN on timestamps (recap)


**Narration:** BETWEEN is fine for dates, not timestamps. Comment SQLTRAP1 for the free PDF, save this, and follow for trap two.
