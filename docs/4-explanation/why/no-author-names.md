# Why spoken questions name no author

**What this is:** the reason names such as Fiore or Koe are refused in most spoken lines.
**Why it exists:** "(Fiore Unschedule)" was once read aloud in the middle of a night question.
**Benefits:** the question stays about the person, and credit still has a clear home.
**How to use it:** put the source in `builder_note`. Credit lines are listed in `allowed_lines`.
**One next step:** move the name, then run `python3 scripts/check_spoken_copy.py`.

## The plain version

A source is for builders and readers, not for the middle of a question. There are two places where saying a name is the point: the lines that give credit, `wording.attribution` and `wording.help`. Keep that credit on every copy.

## Source

Oliver's design call, 2026-12-28, and finding 6 of the [simulated ADHD dry run](../evidence/adhd-dry-run/README.md). What each part is: [anatomy of this repo](../anatomy-of-this-repo.md).
