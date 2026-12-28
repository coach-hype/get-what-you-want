# Get What You Want

**What this is:** a plain guide to a free daily check-in flow that runs with any LLM agent.
**Why it exists:** so people can run the whole day from one written system, with no memory of an earlier chat.
**Benefits:** you get the exact questions, your own words saved as you said them, and one page that explains each step.
**How to use it:** read the short sections below, or start with `INSTALL.md` and `SKILL.md`.
**One next step:** open `INSTALL.md` and follow its first section.

**The ultimate New Year's resolution tool, free.**

## Inspired by Dan Koe, via Ariana Pineda

This repository exists because of a framework that went viral: **Dan Koe's** "How to fix your entire life in 1 day."

- Original article: [How to fix your entire life in 1 day](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1)
- Original X post: [Dan Koe on X](https://x.com/thedankoe/status/2010751592346030461)
- **Ariana Pineda's** Instagram breakdown: [Watch the breakdown](https://www.instagram.com/share/BAgcXOvWs7)

This entire repository was inspired by that framework. The question wording here is an adaptation, not verbatim source text. Attribution to Dan Koe and Ariana Pineda travels with every copy, every generated setup page, and every shared version of the empty system.

## What it does

Get What You Want turns the framework into a daily flow an LLM agent can actually run without drifting:

- **Morning excavation** — a first-thing sequence that digs through pain, anti-vision, and vision.
- **Daytime interrupts** — short check-ins through the day that ask what you are avoiding, chasing, or pretending does not matter.
- **Night-before plan** — lock tomorrow's fixed commitments, non-negotiables, time blocks, and rest first.
- **Evening synthesis** — pull the day into one honest read on what is true, what the enemy is, and what tomorrow's actions are.
- **One exact question at a time** — the runner holds the wording, order, and timing so the agent never improvises a question.
- **Answers verbatim** — your words are saved as you said them, meandering included, with a hash receipt.

## Why voice-first

The viral framework asks people to manage alarms, write answers down, record them, and organize them. That overhead is exactly where most people fall off.

This system removes that burden. You talk — especially if you are hyperverbal and think out loud — and the system holds position, wording, timing, and saving. The agent asks only the next exact question, listens to your answer, logs it verbatim, and knows where the day stands even after a context reset.

## How to start

1. Point an LLM agent at [INSTALL.md](INSTALL.md) and [SKILL.md](SKILL.md).
2. Install the one dependency: `python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt`.
3. Set the answers directory with `GET_WHAT_YOU_WANT_ANSWERS_DIR` (or use the default from `ssot/config.example.json`). Keep it private and local.
4. Run the runner status command:

```bash
GET_WHAT_YOU_WANT_ANSWERS_DIR="$HOME/workspace/daily-questions" \
  python3 flow_runner.py --date "$(TZ=<your-configured-timezone> date +%F)" --status
```

For a quick smoke test that writes nothing to real answers, use a fresh temporary directory:

```bash
GET_WHAT_YOU_WANT_ANSWERS_DIR="$(mktemp -d)" \
  python3 flow_runner.py --date "$(TZ=<your-configured-timezone> date +%F)" --next
```

## How this repo is built

We assume nobody knows anything, and we have no ego about it. We also hold a high bar. Both are on purpose.

- **Four plain rules.** Say what you assume. Keep it simple. Change only what you came to change. Set a goal you can check. The rules come from [Forrest Chang's repo](https://github.com/forrestchang/andrej-karpathy-skills), which is based on Andrej Karpathy's posts about where AI coders go wrong. Karpathy did not write them and has no link to this project.
- **Free to use.** The license is MIT, held by Coach Hype LLC, 2026. See [LICENSE](LICENSE).
- **Scanned skills.** Each `SKILL.md` here scores 0 on NVIDIA's [SkillSpector](https://github.com/NVIDIA/skillspector), version 2.14.0, checked 2026-12-27. Zero means it found nothing risky.
- **Checks run on your own computer.** No cloud bill, no hidden step. Two commands run them all.

Want to help? Start with [CONTRIBUTING.md](CONTRIBUTING.md). You can send feedback without writing any code.

## Privacy

Answers are private and local. The shareable artifact is the empty system — the questions, the runner, the skill, the setup page — never anyone's answers. Nothing in this repository publishes your answers, and workers run against fresh synthetic temporary directories, never live answers.

See [the map of the code](docs/repository-map.md).
