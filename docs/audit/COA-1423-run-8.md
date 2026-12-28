# COA-1423 run 8: Update the docs

**What this is:** the handoff note for step 8 of 11 of the SSOT spine.

**Why it exists:** the next worker starts from this note, not from memory.

**Benefits:** what changed and how it was proved are both on file.

**How to use it:** read the two lines below, then do the next step.

- What changed: Docs and check scripts name the new paths. The hand-kept hash list in `INSTALL.md` is gone; `mirror_setup.py --check-only` does that check.
- Proof: `--check-only` prints ok: true.

**One next step:** add the enforcement tests.
