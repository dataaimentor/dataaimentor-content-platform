# Data Trap #2: round(2.5) is 2

- **Category**: Python
- **Difficulty**: beginner
- **Learning Objective**: Understand the 'banker's rounding' behavior in Python to correctly predict the output of the round() function.

## Technical Explanation
This **data** **trap** occurs because Python uses 'banker's rounding' (round half to even) rather than standard rounding. When you **round** a number ending in **5**, Python checks the preceding digit. If it is even, the result stays even; if odd, it becomes even. Consequently, **round(2.5)** is **2** because 2 is even, while **round(3.5)** would be **4**.

## Key Concepts
- banker's rounding
- round half to even
- floating point data
- asymmetric rounding

## Official References
