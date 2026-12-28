# One turn, from question to "logged"

**What this is:** a picture of what happens during one question.
**Why it exists:** most of the design only makes sense in motion.
**Benefits:** you can see the one moment when "logged" becomes true.
**How to use it:** read it from top to bottom.
**One next step:** run `python3 examples/demo.py` to watch it happen.

```mermaid
sequenceDiagram
    participant P as You
    participant A as Assistant
    participant R as flow_runner.py
    participant F as Answers file
    A->>R: --next
    R->>F: read the day so far
    R-->>A: one exact question
    A->>P: says it word for word
    P->>A: wanders, then answers
    A->>R: --log, with your exact words
    R->>F: add the answer
    R-->>A: receipt, and the next question
    A->>P: "Logged."
```
