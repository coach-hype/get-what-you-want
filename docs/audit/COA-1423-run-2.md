# COA-1423 run 2: Move the data files

**What this is:** the handoff note for step 2 of 11 of the SSOT spine.

**Why it exists:** the next worker starts from this note, not from memory.

**Benefits:** what changed and how it was proved are both on file.

**How to use it:** read the two lines below, then do the next step.

- What changed: `registry.json` and `config.example.json` moved into `ssot/` with `git mv`. Root `questions.json` now links to `ssot/registry.json`. `ssot/README.md` was added.
- Proof: `git status` shows both files as renames.

**One next step:** write the models.
