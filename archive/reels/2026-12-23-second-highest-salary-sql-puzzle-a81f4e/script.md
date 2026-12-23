# Second Highest Salary SQL Puzzle

**Hook:** Can you solve this in one query?

## Scene 1: Can you solve this in one query? (hook)
Second Highest Salary SQL Puzzle

**Narration:** Can you solve this in one query?

## Scene 2: 3 fixes. Locked. (promise)
We unlock them one by one

**Narration:** Here's the answer. Here are the 3 fixes. We unlock them one by one.

## Scene 3: Fix 1 unlocked (unlock)
Now open: LIMIT OFFSET duplicate trap

**Narration:** Fix 1: LIMIT OFFSET duplicate trap.

## Scene 4: LIMIT OFFSET duplicate trap (mechanism)
Tied top salaries shift the offset, returning the wrong row

**Narration:** Tied top salaries shift the offset, returning the wrong row.

## Scene 5: Fix 2 unlocked (unlock)
Now open: DENSE_RANK handles salary ties

**Narration:** Fix 2: DENSE_RANK handles salary ties.

## Scene 6: DENSE_RANK handles salary ties (mechanism)
Same rank for equal values, no skipped positions in result

**Narration:** Same rank for equal values, no skipped positions in result.

## Scene 7: Fix 3 unlocked (unlock)
Now open: Filter NULLs before ranking

**Narration:** Fix 3: Filter NULLs before ranking.

## Scene 8: Filter NULLs before ranking (mechanism)
NULLs sort last and break rank order unless removed first

**Narration:** NULLs sort last and break rank order unless removed first.

## Scene 9: All unlocked (payoff)
Understand multiple SQL patterns to reliably retrieve the second highest salary

**Narration:** That is all of them. Save this before your next interview or on-call.

## Scene 10: Comment DENSERANK for the PDF (cta)
Free PDF in your DMs. Follow @dataaimentor.

**Narration:** Comment DENSERANK and I'll DM you the free guide. Follow for more.
