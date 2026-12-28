# COA-1423 run 3: Write the models

**What this is:** the handoff note for step 3 of 11 of the SSOT spine.

**Why it exists:** the next worker starts from this note, not from memory.

**Benefits:** what changed and how it was proved are both on file.

**How to use it:** read the two lines below, then do the next step.

- What changed: `ssot/models.py` holds one strict, frozen model per section. The new `endpointing`, `wording`, `commitments` and `launch` values are in `ssot/config.example.json`. The `on_ramp` and `walkthroughs` copy is left for COA-1422.
- Proof: both files load; unknown keys fail.

**One next step:** generate the schemas.
