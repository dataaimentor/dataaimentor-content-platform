# Data Trap #2: round(2.5) is 2

**Hook:** Python rounds 2.5 to 2, not 3

## Scene 1: Python rounds 2.5 to 2, not 3 (hook)


**Narration:** Quick one. What does Python print for round of two point five? Most people say three. Your report will disagree.

## Scene 2: Guess the output (code)


```python
>>> round(2.5)
>>> round(3.5)
```

**Narration:** You round prices or scores for a report. Pause and guess both answers before I show you.

## Scene 3: Python rounds half to even (compare)


**Narration:** Python uses banker's rounding. A half goes to the nearest even number, so two point five becomes two.

## Scene 4: Same number, two answers (stat)


**Narration:** I ran both. Python's round gave 2. School-style rounding gives 3. Totals drift without any error.

## Scene 5: The fix: say how to round (code)


```python
from decimal import Decimal, ROUND_HALF_UP
Decimal('2.5').quantize(
  Decimal('1'), rounding=ROUND_HALF_UP)
```

**Narration:** When the rule matters, use Decimal and say half up out loud. Then everyone gets three.

## Scene 6: Never trust round() for money (recap)


**Narration:** Round half to even is the default. Comment PYTRAP1 for the free PDF, save this, and follow for trap three.
