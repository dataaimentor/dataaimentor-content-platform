# Data Engineering Interview: Batch vs Micro-Batch vs Streaming

**Hook:** Stop loading million-row ETL files into Python lists.

## Scene 1: Data Engineering Interview: Batch vs Micro-Batch vs Streaming (hook)
Stop loading million-row ETL files into Python lists.

**Narration:** Stop loading million-row ETL files into Python lists. Let's break down Data Engineering Interview: Batch vs Micro-Batch vs Streaming in under thirty seconds.

## Scene 2: Core Mechanics (concept)
Python generators produce items lazily one at a time using the yield keyword, avoiding full materialization in memory. Unlike lists, a generator cannot be indexed or iterated twice without recreating 

**Narration:** Python generators produce items lazily one at a time using the yield keyword, avoiding full materialization in memory. Unlike lists, a generator cannot be indexed or iterated twice without recreating it.

## Scene 3: Practical Example (code)
Filters active records lazily and only materializes matching IDs at the sink.

```python
def stream_rows(rows):
    for row in rows:
        if row.get('active'):
            yield row['id']

ids = list(stream_rows([{'id': 1, 'active': True}, {'id': 2, 'active': False}]))
print(ids)
```

**Narration:** Here is how it looks in practice. Filters active records lazily and only materializes matching IDs at the sink.

## Scene 4: Avoid This Mistake (takeaway)
Trying to iterate over the same generator object twice.

**Narration:** Watch out for this pitfall: Trying to iterate over the same generator object twice.

## Scene 5: Save & Follow @dataaimentor (cta)
Save this for your next pipeline review. Follow Data AI Mentor for daily Data & AI lessons.

**Narration:** Save this post for reference and follow Data AI Mentor for more practical engineering breakdowns.
