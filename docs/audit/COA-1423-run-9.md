# COA-1423 run 9: Add the enforcement tests

**What this is:** the handoff note for step 9 of 11 of the SSOT spine.

**Why it exists:** the next worker starts from this note, not from memory.

**Benefits:** what changed and how it was proved are both on file.

**How to use it:** read the two lines below, then do the next step.

- What changed: `tests/test_ssot_spine.py` covers cases (a) to (f), frozen values and exact setup-page bytes. The copied-value scan found three copies; all are fixed or marked.
- Proof: 14 tests pass.

**One next step:** add the local hook.
