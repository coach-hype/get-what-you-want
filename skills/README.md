# Skills

**What this is:** the skills in this project, and a blank one to copy.
**Why it exists:** a skill is a page of instructions an AI assistant opens when a job calls for it.
**Benefits:** each one is a short file you can read in a few minutes.
**How to use it:** give the `SKILL.md` file to your assistant and ask for the job it describes.
**One next step:** open [template/SKILL.md](template/SKILL.md). It is the smallest.

| Skill | What it does |
|---|---|
| [template](template/SKILL.md) | A blank skill to copy. [The lesson](../docs/1-tutorials/make-your-first-skill.md) walks you through it. |
| [dry-run](dry-run/SKILL.md) | Checks a plan against a repository and says what would go wrong. It changes nothing. |
| [get-what-you-want-flow](../SKILL.md) | Runs the daily check-ins. It lives at the top of the project because the whole project is its folder. |

## What makes them easy to follow

- The description says what the skill does, when to use it, and when not to.
- The steps are numbered, and each starts with a verb.
- There is an example of a good result.
- Anything only some readers need sits in `references/`, so it is not loaded each time.

The format is the open [Agent Skills](https://agentskills.io/specification) one. The shape follows [Anthropic's skills repo](https://github.com/anthropics/skills).
