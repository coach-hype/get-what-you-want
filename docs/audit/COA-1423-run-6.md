# COA-1423 run 6: Thin out registry.py

**What this is:** the handoff note for step 6 of 11 of the SSOT spine.

**Why it exists:** the next worker starts from this note, not from memory.

**Benefits:** what changed and how it was proved are both on file.

**How to use it:** read the two lines below, then do the next step.

- What changed: `registry.py` keeps its function names and return shapes and reads through the loader. `endpoint_silence_ms` was added.
- Proof: `python3 registry.py` reports matching totals.

**One next step:** move the other callers.
