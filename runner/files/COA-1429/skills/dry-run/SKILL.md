---
name: dry-run
description: "Simulates a planned code change without touching anything and reports what would go wrong. Use when someone asks for a dry run, wants a plan or issue checked against a repository before building, or is about to open a pull request. Not for writing the change, fixing bugs, or reviewing a finished diff."
---

# Dry run

**What this is:** a read-only walk through a planned change, before anyone builds it.
**Why it exists:** a plan can name a file that is not there, or break a test nobody thought of.
**Benefits:** you find the snags while they are still cheap to fix.
**How to use it:** give the three facts below, then follow the steps.
**One next step:** ask for the three facts if any is missing.

## What you need

1. The repository folder.
2. The branch the change starts from.
3. The planned change: a list of issues, or a few sentences.

## Rules

- Read only. Create, edit and delete nothing. Run only commands that read.
- Report what you saw in a file. Mark anything else as a guess.
- Report only what the plan does not already say.

## Steps

1. List the planned items in build order. An item that needs another one comes after it.
2. For each item, picture the repository as it will be once the earlier items are in.
3. Look up each file, function, constant, line and command the item names. Note any that is missing or works in another way.
4. Search the tests for what the item changes. Note each test that would break, by name.
5. Find files that are generated from others. Note each one the item changes the source of, when the plan does not say to make it again.
6. Note each step that cannot be done as written, and why.
7. If the repository ships a skill or prompt that a model always loads, add up its size once all items are in: lines, and about how many tokens.

## Report

For each item write `CLEAR`, or a numbered list. Each entry has the file and line, what a builder would hit, and the exact words of the plan to change. End with the always-loaded size, if step 7 applies. Add nothing else.

Example:

> **Item 1, add a search command:** CLEAR
> **Item 2, rename the config key:**
> 1. `settings.py:41` reads the old key. The plan names only `main.py`. Add "and `settings.py`" to step 2.
> 2. `test_loads_defaults` checks the old key and would fail. Add "update `test_loads_defaults`".
>
> Always loaded: 120 lines, about 1,500 tokens.

## Test prompts

These should start this skill:

- "Do a dry run of these three issues on my branch."
- "Before I build this, check the plan against the repo."
- "What would break if I did this change? Don't edit anything."

These should not:

- "Build this feature."
- "Review my pull request."
- "Why does this test fail?"
