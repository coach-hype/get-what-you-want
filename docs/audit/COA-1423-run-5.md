# COA-1423 run 5: Write the loader

**What this is:** the handoff note for step 5 of 11 of the SSOT spine.

**Why it exists:** the next worker starts from this note, not from memory.

**Benefits:** what changed and how it was proved are both on file.

**How to use it:** read the two lines below, then do the next step.

- What changed: `ssot/loader.py` is the only code that opens an SSOT file. Errors name the file, the field and one fix.
- Proof: `tests/test_ssot_spine.py` loader tests pass.

**One next step:** make `registry.py` use it.
