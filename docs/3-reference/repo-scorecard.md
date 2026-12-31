# Scorecard: this repo against five we admire

**What this is:** fifty yes-or-no checks, scored before and after the version 3.0.0 cleanup.
**Why it exists:** "clean" is a matter of taste until you say what you are checking.
**Benefits:** you can see what a well-kept repo does, and where this one still falls short.
**How to use it:** read the last column. Copy a table and score your own repo.
**One next step:** pick one line from [what is still missing](#what-is-still-missing).

We chose the checks ourselves on 2026-12-28, after reading each source. The five projects did not write them, and this is not a badge or a review by any of them. A check gets one point for yes and none for partly. "Before" is commit `93fba1f`. "After" was last updated on 2026-12-30, for version 3.14.0.

| Model | What we take from it | Before | After |
|---|---|---|---|
| [FastAPI](https://github.com/fastapi/fastapi) | A front page that teaches | 2 of 10 | 8 of 10 |
| [Anthropic's skills](https://github.com/anthropics/skills) | One folder and one short file per skill | 4 of 10 | 9 of 10 |
| [micrograd](https://github.com/karpathy/micrograd) | Small enough to read in one sitting | 4 of 10 | 7 of 10 |
| [Diátaxis](https://diataxis.fr/start-here/) | Four kinds of help, kept apart | 5 of 10 | 9 of 10 |
| [OpenSSF Best Practices](https://github.com/coreinfrastructure/best-practices-badge/blob/main/criteria/criteria.yml) | Safe to use and to contribute to | 5 of 10 | 9 of 10 |
| **Total** | | **20 of 50** | **42 of 50** |

## FastAPI

| Check | Before | After | Evidence |
|---|---|---|---|
| The first lines say what it is | yes | yes | [README](../../README.md) |
| The setup can be pasted | yes | yes | [README, Start here](../../README.md#start-here) |
| Proof is near the top | no | yes | [README, See it work](../../README.md#see-it-work) |
| The front page shows an example and its output | no | yes | Same section, built from [demo.py](../../examples/demo.py) |
| A step-by-step lesson goes deeper | no | yes | [First check-in](../1-tutorials/first-check-in.md) |
| The examples are real files that tests run | no | yes | [test_show_and_tell.py](../../tests/test_show_and_tell.py) |
| Each version lists what changed | no | yes | [CHANGELOG](../../CHANGELOG.md) |
| The docs have their own website | no | no | |
| Anyone can see the tests passing in public | no | yes | <!-- fill [Test lab runs]({{launch.repo_url}}/actions/workflows/{{launch.test_workflow}}) -->[Test lab runs](https://github.com/coach-hype/get-what-you-want/actions/workflows/lab.yml)<!-- /fill --> |
| One command installs it as a package | no | no | You download the folder |

## Anthropic's skills

| Check | Before | After | Evidence |
|---|---|---|---|
| The top of each file holds only a name and a description | yes | yes | [SKILL.md](../../SKILL.md) |
| The description says what it does and when to use it | yes | yes | [dry-run](../../skills/dry-run/SKILL.md) |
| Each file is under 500 lines | yes | yes | [test_skill.py](../../tests/test_skill.py) |
| The license covers the skills | yes | yes | [LICENSE](../../LICENSE) |
| Detail that few readers need is in a separate file | no | yes | [test-prompts.md](../../skills/dry-run/references/test-prompts.md) |
| Each skill has an example | no | yes | [SKILL.md](../../SKILL.md) |
| There is a blank skill to copy | no | yes | [template](../../skills/template/SKILL.md) |
| One page lists the skills | no | yes | [skills/README.md](../../skills/README.md) |
| Each skill has its own folder with the same name | no | no | The main skill is the top folder, because the program is part of it |
| It installs from a plugin marketplace | no | yes | [Claude Code plugin](../../plugins/claude/skills/set-up/SKILL.md) |

## micrograd

| Check | Before | After | Evidence |
|---|---|---|---|
| The first paragraph gives the whole idea | yes | yes | [README](../../README.md) |
| There is a picture of how it works | yes | yes | [c4/parts.md](../c4/parts.md) |
| It needs almost nothing installed | yes | yes | [One package](../../requirements.txt) |
| One command runs the tests | yes | yes | [CONTRIBUTING](../../CONTRIBUTING.md) |
| The front page shows code output you can repeat | no | yes | [README, See it work](../../README.md#see-it-work) |
| One command runs a demo | no | yes | `python3 examples/demo.py` |
| Each main idea has a version you can read in a minute | no | yes | [Six files](../../examples/good-habits/README.md) of 31 lines or fewer |
| The whole program can be read in one sitting | no | no | About 13,000 lines; micrograd's engine is 94 |
| Each program file is under 200 lines | no | no | The longest is over 1,500 |
| The top folder has ten entries or fewer | no | no | 47 before, 29 now |

## Diátaxis

| Check | Before | After | Evidence |
|---|---|---|---|
| How-to pages are about a job | yes | yes | [2-how-to](../README.md) |
| Reference pages list the commands and fields | yes | yes | [store.md](store.md) |
| Reference pages follow the shape of the code | yes | yes | [Map of the code](repository-map.md) |
| There are pages that explain why | yes | yes | [The aim](../4-explanation/aim-and-principles.md) |
| Pages link to what to read next | yes | yes | "One next step" on each page |
| There is a lesson | no | yes | [1-tutorials](../1-tutorials/first-check-in.md) |
| Each kind has its own folder | no | yes | [TRIADIC.md](../TRIADIC.md) |
| The list of docs is sorted by what you need | no | yes | [docs/README.md](../README.md) |
| A check stops a page landing outside the folders | no | yes | [triadic.py](../../scripts/triadic.py) |
| No page does two jobs | no | no | [Voice adapter](voice-adapter.md) mixes facts and reasons |

## OpenSSF Best Practices

These ten come from the passing level, which has many more. No badge has been applied for.

| Check | Before | After | Evidence |
|---|---|---|---|
| An open license in the usual place | yes | yes | [LICENSE](../../LICENSE) |
| How to contribute, and what is expected | yes | yes | [CONTRIBUTING](../../CONTRIBUTING.md) |
| Reference docs for the commands | yes | yes | [3-reference](../README.md) |
| A public place to report bugs | yes | yes | <!-- fill [GitHub issues]({{launch.repo_url}}/issues) -->[GitHub issues](https://github.com/coach-hype/get-what-you-want/issues)<!-- /fill --> |
| Tests that one command runs | yes | yes | [CONTRIBUTING](../../CONTRIBUTING.md) |
| How to report a security problem in private | no | yes | [SECURITY](../../SECURITY.md) |
| Notes for each version | no | yes | [CHANGELOG](../../CHANGELOG.md) |
| A written rule that new behavior needs a test | no | yes | [CONTRIBUTING, house rules](../../CONTRIBUTING.md#a-few-house-rules) |
| A tool that scans the code for mistakes | no | yes | [check-lint.sh](../../scripts/check-lint.sh) |
| Each version is tagged | no | no | |

## What is still missing

- **Version tags.** The first release is planned for January 1, 2027. It should get one.
- **Long program files.** `flow/reply_obligations.py`, `flow/voice_adapter.py` and `flow/repair_amend.py` each run past 1,000 lines. The six small examples are the way in until they are split.
- **The main skill's folder.** It sits at the top, so its folder name depends on where you put the project. The installed link does get the right name.
