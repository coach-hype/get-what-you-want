# Why spoken lines name no agent or tool

**What this is:** the reason names such as Muse or Claude are refused in spoken words.
**Why it exists:** this project runs on many assistants, and a name in a line is wrong for everyone else.
**Benefits:** a fork works with your assistant without editing every line.
**How to use it:** say what happens, and put the tool's name in `builder_note`.
**One next step:** reword your line, then run `python3 scripts/check_spoken_copy.py`.

## The plain version

A listener does not need to know which program does a job. "The assistant proposes, you confirm" is true on any assistant. The list of names is in `ssot/language_rules.json`.

## Source

Oliver's design call, 2026-12-28, and finding 6 of the [simulated ADHD dry run](../evidence/adhd-dry-run/README.md). What each part is: [anatomy of this repo](../anatomy-of-this-repo.md).
