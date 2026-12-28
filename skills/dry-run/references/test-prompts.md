# Test prompts for the dry-run skill

**What this is:** requests that should start the skill, and requests that should not.
**Why it exists:** a skill that starts at the wrong time gets in the way.
**Benefits:** you can tell whether a new description still works.
**How to use it:** say each line to your assistant in a new chat and see whether it opens the skill.
**One next step:** try the first line.

These should start this skill:

- "Do a dry run of these three issues on my branch."
- "Before I build this, check the plan against the repo."
- "What would break if I did this change? Don't edit anything."

These should not:

- "Build this feature."
- "Review my pull request."
- "Why does this test fail?"
