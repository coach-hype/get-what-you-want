# COA-1423 run 7: Move the callers

**What this is:** the handoff note for step 7 of 11 of the SSOT spine.

**Why it exists:** the next worker starts from this note, not from memory.

**Benefits:** what changed and how it was proved are both on file.

**How to use it:** read the two lines below, then do the next step.

- What changed: All 15 flagged files use the loader. The setup page list is now `SETUP_EMBED_FILES`. The page still ignores `GET_WHAT_YOU_WANT_CONFIG`, as before; cold boot caught a slip there and it was fixed.
- Proof: the path scan finds nothing.

**One next step:** update the docs.
