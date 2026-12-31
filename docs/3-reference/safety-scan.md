# The safety scan, all of it

**What this is:** what NVIDIA's SkillSpector said about this repo, the good score and the bad one.
**Why it exists:** a page that shows you only its best number is selling you something.
**Benefits:** you can see each kind of flag, where it is, and what we found when we read it.
**How to use it:** read the two results, then run the scan yourself with the command at the end.
**One next step:** open one file from the table and check our word against it.

[SkillSpector](https://github.com/NVIDIA/skillspector) is a free scanner that NVIDIA makes for AI skills. These are our own runs of version 2.14.0 on 2026-12-31, with its AI review turned off. NVIDIA has not reviewed this project and does not endorse it.

## The files your AI reads

| File | Score, 0 is best | What it says |
|---|---|---|
| `SKILL.md` | 0 | LOW, CAUTION |
| `skills/dry-run/SKILL.md` | 0 | LOW, CAUTION |
| `skills/template/SKILL.md` | 0 | LOW, SAFE |
| `plugins/claude/skills/set-up/SKILL.md` | 0 | LOW, SAFE |

It found no security issues in any of them. Two of them still say "CAUTION". The report does not give a reason for that word, but it marks the same two scans as partial, because those files point to other files that were "not completely inspected". The two that say "SAFE" are marked complete, one of them with caveats.

## The whole folder

| Score | What it says | Findings | High risk | Files it could read |
|---|---|---|---|---|
| 100 | CRITICAL, DO_NOT_INSTALL | 223 | 46 | 92% |

That is the worst score there is. SkillSpector looks for patterns that bad skills use, and a program with a big test suite uses many of the same ones. We read all 46 high-risk flags. This is what they were.

| What it flagged | How many | What is there |
|---|---|---|
| "Env Variable Harvesting" | 26 | Tests and checks that start this program with a copy of your computer's settings, so it runs the same way. Nothing is sent anywhere. |
| "Memory Manipulation" | 4 | The error message "corrupt state", shown when a saved file is damaged. |
| "Credential Access" | 4 | Three checks that list `.env` so private files stay out of a copy, and a test file with the made-up name `secret.txt`. |
| "Hidden Instructions" | 3 | A comment in the decisions page, used by one of our checks. |
| "Anti-Refusal Statement" | 3 | "NEVER add warning badges, missed task lists, or broken streak counters." |
| "Backdoor persistence" | 2 | Setup steps for putting your check-in times on your computer's own schedule. |
| Four others | 4 | One line each: the change log saying "update SKILL.md", setup switching to its own Python, a test that starts the program, and a file the scanner read only in part. |

We found no code in it that sends your answers anywhere. That is our reading, and we made the thing. So look for yourself.

We did not read each of the medium and low flags one by one. The scan also could not reach the online list of known package problems from the computer we ran it on, so this result does not cover that.

## Run it yourself

```bash
uvx --python 3.13 --from skillspector==2.14.0 skillspector scan . --no-llm
```

For only the files your AI reads, with the score checked against ours: `python3 scripts/check_skill_safety.py`.

The numbers on this page come from `visual/scan.json`.
