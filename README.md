# Get What You Want: Dan Koe's "fix your life in 1 day," rebuilt to stick.

**Free, open-source, voice-first. Built for ADHD brains.**

**What this is:** a daily check-in you talk to. It asks short questions, keeps your words, and turns what you say you'll do into a small list.
**Why it exists:** a famous plan asked for alarms, notes and a good memory. Some of us think out loud and lose the notes.
**Benefits:** you talk, it keeps your place, and nothing depends on you or the AI remembering.
**How to use it:** give this folder to an AI assistant you can talk to. It reads [SKILL.md](SKILL.md) and asks the first question.
**One next step:** follow [Start here](#start-here). It takes about ten minutes.

## Inspired by Dan Koe, via Ariana Pineda

Dan Koe's "How to fix your entire life in 1 day" went viral. I tried it. And here's what happened. And here's what I did about the parts that didn't work for me.

- Read the source: [Dan Koe's letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1) and [his X post](https://x.com/thedankoe/status/2010751592346030461).
- Watch the version that got me started: [Ariana Pineda's breakdown](https://www.instagram.com/share/BAgcXOvWs7).

The six daytime check-in times are Dan Koe's own. The question wording here is an adaptation, not his text, and this is not his product. Please keep both names on every copy.

The part that didn't work for me was the setup. Set the alarms. Write it down. Keep it all in order. I have ADHD, I'm autistic, and I think by talking. So I built one that listens. *Oliver, [Coach Hype](https://coachhype.com)*

## In plain words

You talk, and it listens. It asks the day's questions out loud and lets you wander, because the plan lives in a rulebook and a record, not in the AI's memory. It always comes back to the question you left open, catches what you add late, and never says something is saved until it is. When you finish, everything you said you'd do becomes a short list: do it now, put it on the calendar, decide it, or park it. Nothing lives only in the conversation, so neither you nor the AI has to remember it.

## What a day looks like

```mermaid
flowchart LR
    A["Morning<br/>What do you want?<br/>What are you done with?"] --> B["Six short check-ins<br/>What are you avoiding<br/>right now?"]
    B --> C["Night before<br/>What is fixed<br/>tomorrow?"]
    C --> D["Evening<br/>What was true today?"]
    D --> E["Your list<br/>do it, date it,<br/>decide it, or park it"]
```

You can wander. You can stop. You can say "skip." The question waits, and tomorrow starts clean.

## Who it is for

Adults who want a daily ritual, help with planning, and a plan that bends on a hard day. It was built for ADHD brains first. It is a New Year's resolution tool that still works in March. First release: January 1, 2027.

It is not therapy, and it is not for a crisis. If you are in danger or thinking about hurting yourself in the US, call or text 988.

## Start here

You need a computer with [Python](https://www.python.org/downloads/) and an AI assistant that can run commands. One you can talk to works best.

1. Press the green **Code** button on this page, then **Download ZIP**. Open the ZIP.
2. Open a terminal in that folder and paste this:

   ```bash
   python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
   ```

3. See the first question. This test saves nothing you need to keep:

   ```bash
   GET_WHAT_YOU_WANT_ANSWERS_DIR="$(mktemp -d)" python3 flow_runner.py --date "$(date +%F)" --next
   ```

4. Tell your assistant: **"Read INSTALL.md and SKILL.md in this folder, set it up for me, and ask me the first question."**

Its name is GeeViz, as in Grand Vizier. "Gee whiz" works too.

## Need help with something smaller first?

This project is one door into the same house. Pick the one that fits the problem you have today. Each page takes one small problem and fixes it.

| If this is you | Try | See it work |
|---|---|---|
| "I have nine things to do and can't start one." | [Flourishing Engine](https://www.coachhype.com/#flourish-engine) | [Walkthrough](docs/walkthroughs/flourishing-engine.md) |
| "My AI coder keeps forgetting my rules." | [The Antidote](https://sloppyxbaby.com) | [Walkthrough](docs/walkthroughs/the-antidote.md) |
| "They read my text and said nothing." | [Rel8r](https://rel8r.me) | [Walkthrough](docs/walkthroughs/rel8r.md) |
| "My character's face changes in each picture." | [Continuity Bible](https://github.com/enclave402/continuity-bible) | [Walkthrough](docs/walkthroughs/continuity-bible.md) |

## Privacy

Your answers stay on your computer, in a folder you choose. This project sends them nowhere. The AI assistant you pick will hear them, so check its own privacy page. What we share here is the empty system: the questions and the program, never anyone's answers.

## For developers

Get What You Want is a voice-first, task-oriented dialogue system that runs a daily identity practice adapted from Dan Koe's framework, by way of Ariana Pineda. A deterministic state machine owns the dialogue policy, not the language model. It tracks dialogue state against a canonical question registry, picks the next action, and hands the model a turn envelope to say. Each question becomes a durable reply obligation held in an outbox until it's answered or repaired, so an open slot survives branching answers, meta-talk and interruptions. The voice layer handles endpointing and barge-in, confirms playback, and falls back to another channel, with watchdogs on delivery and response. Late additions are amendment records against the right slot, never silent edits. Each turn carries provenance marking that separates framework from conversation, and a conformance check verifies the session log against the registry. The runner's next step is injected into context by construction, so nothing relies on the model's memory. After each check-in, commitment-to-action closure pulls out action items, reconciles them against one outstanding-items ledger, and binds each one to do now, calendar, decide or park, with approval gating, and closes it only with a receipt. Idempotent operations and cold-boot portability let any fresh agent resume from saved state alone.

This is an achievement framework, not a model wrapper. It makes no model calls and is tied to no vendor. It works best with full-duplex voice hosts, the kind you can talk over: Claude Duo, ChatGPT DOTS, Grok Bot and Muse Bot. Hosts that take turns work too.

- [Why it is built this way](docs/aim-and-principles.md)
- [Map of the code](docs/repository-map.md)
- [Where a simulated first day got stuck](docs/research/adhd-dry-run/README.md)
- [The one home for every value](ssot/README.md)
- [How a turn works](docs/dialogue-turn-envelope.md)

## How this repo is built

We assume nobody knows anything, and we have no ego about it. We also hold a high bar. Both are on purpose.

- **Four plain rules.** Say what you assume. Keep it simple. Change only what you came to change. Set a goal you can check. The rules come from [Forrest Chang's repo](https://github.com/forrestchang/andrej-karpathy-skills), which is based on Andrej Karpathy's posts about where AI coders go wrong. Karpathy did not write them and has no link to this project.
- **Free to use.** The license is MIT, held by Coach Hype LLC, 2026. See [LICENSE](LICENSE).
- **Scanned skills.** Each `SKILL.md` here scores 0 on NVIDIA's [SkillSpector](https://github.com/NVIDIA/skillspector), version 2.14.0, checked 2026-12-27. Zero means it found nothing risky.
- **Checks run on your own computer.** No cloud bill, no hidden step. Two commands run them all.

Want to help? Start with [CONTRIBUTING.md](CONTRIBUTING.md). You can send feedback without writing any code.

