# Who uses it and what it touches

**What this is:** the whole project as one box, with everything around it (C4 level 1).
**Why it exists:** before the parts make sense, you need to see where the edges are.
**Benefits:** one look shows what stays on your computer.
**How to use it:** follow the arrows from "You".
**One next step:** look inside the box, at [the parts](parts.md).

```mermaid
flowchart LR
    P(["You"]) <-->|talk| A["Your AI assistant<br/>made by someone else;<br/>it hears what you say"]
    A <-->|"runs commands,<br/>reads their output"| G["Get What You Want<br/>picks the question,<br/>saves the answer"]
    G -->|"your exact words"| F[("Answers folder<br/>on your computer")]
    A -.->|"optional copy"| S["Space<br/>a page to look back on"]
```
