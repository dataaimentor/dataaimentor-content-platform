# Preventing Prompt Injection in Tool-Calling Agents

## Slide 1: Preventing Prompt Injection in Tool-Calling Agents
- Understand how Preventing Prompt Injection in Tool-Calling Agents works in production pipelines and when to apply it.

## Slide 2: Core Mechanics
- Python generators produce items lazily one at a time using the yield keyword, avoiding full materialization in memory. Unlike lists, a generator cannot be indexed or iterated twice
- Lazy evaluation with yield
- Constant memory footprint per item
- Single-pass iterator exhaustion

## Slide 3: Production Pattern
- Filters active records lazily and only materializes matching IDs at the sink.

```python
def stream_rows(rows):
    for row in rows:
        if row.get('active'):
            yield row['id']

ids = list(stream_rows([{'id': 1, 'active': True}, {'id': 2, 'active': False}]))
print(ids)
```

## Slide 4: Common Pitfalls to Avoid
- Trying to iterate over the same generator object twice.
- Calling len() directly on a generator instead of a sized collection.

## Slide 5: Key Takeaways
- Understand how Preventing Prompt Injection in Tool-Calling Agents works in production pipelines and when to apply it.
- Lazy evaluation with yield
- Constant memory footprint per item

## Slide 6: Save & Share With Your Team
- Bookmark this carousel for architecture & interview prep.
- Source: https://docs.python.org/3/glossary.html#term-generator
