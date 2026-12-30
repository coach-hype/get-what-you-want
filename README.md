# Get What You Want: Dan Koe's "fix your life in 1 day," rebuilt to stick.

![Get What You Want: Dan Koe's "fix your life in 1 day," rebuilt to stick. Free, open-source, voice-first. Built for ADHD brains.](visual/hero.png)

**Free, open-source, voice-first. Built for ADHD brains.**<br>
[![Test lab](https://github.com/enclave402/get-what-you-want/actions/workflows/lab.yml/badge.svg?branch=main)](https://github.com/enclave402/get-what-you-want/actions/workflows/lab.yml) MIT license. Python 3.11 or newer. Mac and Linux.

**What this is:** a daily check-in you talk to. It asks short questions, keeps your words, and turns what you say you'll do into a small list.

**Why it exists:** a famous plan asked for alarms, notes and a good memory. Some of us think out loud and lose the notes.

**Benefits:** you talk, it keeps your place, and nothing depends on you or the AI remembering.

**How to use it:** paste one message into an AI assistant you can talk to. It sets this up and asks the first question.

**One next step:** copy the message in [Start here](#start-here). It takes about ten minutes.

**Credit:** inspired by Dan Koe's "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda ([breakdown](https://www.instagram.com/share/BAgcXOvWs7)). This is an adaptation, not his product.

[![Start here](visual/button-start.svg)](#start-here)
[![Show me the code](visual/button-code.svg)](#for-developers)


## See it work

A real run, with made-up answers. Play it back with `python3 examples/demo.py`. It needs Python and nothing else. After setup, the same command runs it live.

![A chat of a real run with made-up answers: GeeViz asks, You answer, the program logs a receipt, the chat is lost, and your list keeps its place.](visual/demo.svg)

<details>
<summary>Show the text</summary>

```text
   GeeViz | What is the dull, persistent dissatisfaction you have learned to
          | tolerate?
      You | A kitchen I can't cook in. ACTION: Clear one shelf
  program | Logged M01 pain_tolerate. Receipt 8fc7892e.
   GeeViz | What are the three complaints you have repeated most over the
          | past year, and what has not changed about them?
      You | I'm always tired.

  -- the chat is lost. A new assistant opens the folder. --

  program | Still on M02. Missing: 2 more complaints (complaints repeated
          | most over the past year); 1 more unchanged (what has not changed
          | about them)
your list | [ ] Clear one shelf (open)
```

</details>

**You will forget this page exists.** So will we. A star is a bookmark: press **Star** at the top, and this waits in [your stars](https://github.com/stars) for the day you need it.

<img src="visual/voice-line.svg" width="800" alt="A voice drawn in rainbow bars, settling to gold">

## Start here

Pick your assistant. Copy its message. Paste it in. That's your whole first step.

On your phone? This runs on a computer. Send yourself the link.

**Claude Duet**

```text
Set up Get What You Want for me.
It is here: https://github.com/enclave402/get-what-you-want
Read hosts/claude/SETUP.md, INSTALL.md and SKILL.md first.
Then run python3 scripts/setup.py for me.
Ask me its questions one at a time.
Set the check-ins as tasks that repeat.
When it is ready, ask me the first check-in question.
If you can't run programs or keep files, tell me and stop.
```

**Muse Bot**

```text
Set up Get What You Want for me.
It is here: https://github.com/enclave402/get-what-you-want
Read hosts/muse/SETUP.md, INSTALL.md and SKILL.md first.
Then run python3 scripts/setup.py for me.
Ask me its questions one at a time.
Keep the folder on your own computer, and set the check-in times.
When it is ready, ask me the first check-in question.
If you can't run programs or keep files, tell me and stop.
```

<details>
<summary><b>ChatGPT Dots, Grok Bot, or any other</b></summary>

**ChatGPT Dots**

```text
Set up Get What You Want for me.
It is here: https://github.com/enclave402/get-what-you-want
Read hosts/chatgpt/SETUP.md, INSTALL.md and SKILL.md first.
Then run python3 scripts/setup.py for me.
Ask me its questions one at a time.
Check that a new chat can still find the folder.
When it is ready, ask me the first check-in question.
If you can't run programs or keep files, tell me and stop.
```

**Grok Bot**

```text
Set up Get What You Want for me.
It is here: https://github.com/enclave402/get-what-you-want
Read hosts/grok/SETUP.md, INSTALL.md and SKILL.md first.
Then run python3 scripts/setup.py for me.
Ask me its questions one at a time.
Make one routine for each check-in.
When it is ready, ask me the first check-in question.
If you can't run programs or keep files, tell me and stop.
```

**Any other assistant**

```text
Set up Get What You Want for me.
It is here: https://github.com/enclave402/get-what-you-want
Read hosts/SETUP.md, INSTALL.md and SKILL.md first.
Then run python3 scripts/setup.py for me.
Ask me its questions one at a time.
If you can't send me messages on a schedule, say so. I'll say "check in."
When it is ready, ask me the first check-in question.
If you can't run programs or keep files, tell me and stop.
```

</details>

**What happens next.** It asks your name, your time zone, whether the check-in times suit you, and where to keep your answers. Then it asks the first question. Say "skip" to any question you don't want.

**Which assistants work today.** Ones that can run programs and keep files on a computer. A plain web chat can't do that yet. It has nowhere to run Python, and it loses the files between chats. [See what has been tested](hosts/README.md).

**When it goes wrong**

- **It says it can't open files or run programs.** That assistant won't work yet. Try one that can, or use the terminal steps below.
- **"Python not found."** Install [Python](https://www.python.org/downloads/) 3.11 or newer. Close the terminal, open a new one, and try again.
- **You're on Windows.** It doesn't run there yet. Use a Mac or Linux computer for now.
- **Setup says a package is missing.** Run `python3 scripts/setup.py` again. It repairs itself.
- **Something else?** [Tell us where you got stuck](https://github.com/enclave402/get-what-you-want/issues/new?template=i-got-stuck.md). One sentence is enough.

<details>
<summary><b>Use Claude Code? There's a plugin</b></summary>

Type these two lines in Claude Code, one at a time. The plugin holds one short skill that sets this up for you. The program stays in its own folder, where updates can't touch your settings.

```text
/plugin marketplace add enclave402/get-what-you-want
/plugin install get-what-you-want@get-what-you-want
```

Then say: "Set up Get What You Want."

</details>

<details>
<summary><b>Or use a terminal</b></summary>

You need [Python](https://www.python.org/downloads/) 3.11 or newer.

1. Press the green **Code** button on this page, then **Download ZIP**. Open the ZIP.
2. Open a terminal in that folder and paste this one command:

   ```bash
   python3 scripts/setup.py
   ```

   It makes the private Python, installs the packages, asks four questions (your name, time zone, whether the check-in times suit you, answers folder), saves `config.json`, then runs the doctor. Run it again any time to repair the packages. It never changes settings you saved.

3. See the first question. This try-out uses a throwaway folder, so nothing is kept:

   ```bash
   GET_WHAT_YOU_WANT_ANSWERS_DIR="$(mktemp -d)" python3 flow_runner.py --date "$(date +%F)" --next
   ```

</details>

Its name is GeeViz, as in Grand Vizier. "Gee whiz" works too.

## What it's built on

A little help, kept up, beats a big plan you can't hold. That's the idea here, and nothing depends on you remembering. This is where the pieces come from.

- Dan Koe's letter started it. It had over 12,800 likes and 2,400 restacks on Dec 30, 2026. ([see it](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [the code](./ssot/registry.json))
- One news site reported 150 million views for his X article. ([see it](https://www.kucoin.com/news/flash/dan-koe-s-article-on-x-hits-150m-views-sparks-discussion-on-solo-creator-earnings))
- Ariana Pineda's video is how it reached us. It had 89.9K likes and 642 comments on Dec 30, 2026. ([see it](https://www.instagram.com/reel/DfWYlogK5mS/))
- Putting play first, and saying "I choose to start," come from Neil Fiore's The Now Habit. The 2007 edition is still sold new. ([see it](https://www.penguinrandomhouse.com/books/300389/the-now-habit-by-fiore-neil/9781585425525), [the code](./flow/unschedule.py))
- King and queen language comes from Moore and Gillette's The King Within. That is Jungian theory, not tested research. ([see it](https://openlibrary.org/works/OL15410800W))

This is an adaptation of Dan Koe's work, not his product.

<details>
<summary><b>What the research says, and what it doesn't</b></summary>

These studies tested the ideas, not this tool.

- Picture what you want, then what's in your way. A review of 21 papers found a small to medium gain. The real gain may be smaller, because studies that work get published more. ([study](https://pmc.ncbi.nlm.nih.gov/articles/PMC8149892/))
- Make an if-then plan, such as "If it's 5:00, then I walk." One review pooled 642 tests of plans like that. It asked when they work best. ([study](https://doi.org/10.1080/10463283.2024.2334563))
- Keep track of what you do. Across 122 tests of diet and exercise programs, tracking explained more of the difference in results than any other step. That review didn't look at life goals. ([study](https://pubmed.ncbi.nlm.nih.gov/19916637/))

</details>

## Inspired by Dan Koe, via Ariana Pineda

Dan Koe's "How to fix your entire life in 1 day" went viral. I tried it. And here's what happened. And here's what I did about the parts that didn't work for me.

Read his letter. Then watch Ariana Pineda's breakdown, the one that got me started. Give them the like before you give us the star. Both are linked at the top of this page.

**Get the book, too.** Neil Fiore's *The Now Habit* is where play comes first and "I have to" becomes "I choose to." The first edition is older than some of the people reading this. It still works. [Buy it new](https://www.penguinrandomhouse.com/books/300389/the-now-habit-by-fiore-neil/9781585425525), or [find a library copy](https://openlibrary.org/works/OL4439701W).

The six daytime check-in times are Dan Koe's own. The question wording here is an adaptation, not his text, and this is not his product. Please keep both names on every copy.

The part that didn't work for me was the setup. Set the alarms. Write it down. Keep it all in order. I have ADHD, I'm autistic, and I think by talking. So I built one that listens. *Oliver, [Coach Hype](https://coachhype.com)*

## In plain words

You talk, and it listens. It asks the day's questions out loud and lets you wander, because the plan lives in a rulebook and a record, not in the AI's memory. It always comes back to the question you left open, catches what you add late, and never says something is saved until it is. When you finish, everything you said you'd do becomes a short list: do it now, put it on the calendar, decide it, or park it. Nothing lives only in the conversation, so neither you nor the AI has to remember it.

## What a day looks like

<table>
  <tr>
    <td align="center" width="33%">
      <img src="visual/art/L06-s01.webp" width="280" alt="A garden at sunrise with paths meeting at a pillar"><br>
      <em>Morning: What do you want? What are you done with?</em>
    </td>
    <td align="center" width="33%">
      <img src="visual/art/L18-s01.webp" width="280" alt="A hand on a ship's tiller beside an open compass"><br>
      <em>Daytime: Six short check-ins. What are you avoiding right now?</em>
    </td>
    <td align="center" width="33%">
      <img src="visual/art/L17-s02.webp" width="280" alt="An empty throne inside a pyramid of light"><br>
      <em>Evening: What was true today?</em>
    </td>
  </tr>
</table>

*Pictures: [visual/LICENSE-ART.md](visual/LICENSE-ART.md) (not covered by MIT).*

```mermaid
flowchart LR
    A["Morning<br/>What do you want?<br/>What are you done with?"] --> B["Six short check-ins<br/>What are you avoiding<br/>right now?"]
    B --> C["Night before<br/>What is fixed<br/>tomorrow?"]
    C --> D["Evening<br/>What was true today?"]
    D --> E["Your list<br/>do it, date it,<br/>decide it, or park it"]
```

You can wander. You can stop. You can say "skip." The question waits, and tomorrow starts clean.

## Queer on purpose

If the life you want has two boyfriends and a garden, it saves those exact words.

The voice in our banner starts as a rainbow, passes through the trans flag, and ends at a crown. That's the whole idea. You show up loud and uneven, and you still get to rule your own day.

Setup asks four things: a name, a time zone, your check-in times and a folder. Use the name you want. None of the questions asks your gender, and none assumes a husband or a wife.

## Your page

![The space page on sample data: today's next check-in question and the Test data label](visual/space-sample.png)

*Sample data only: the page shows made-up answers and the "Test data" label.*

## Who it is for

Adults who want a daily ritual, help with planning, and a plan that bends on a hard day. It was built for ADHD brains first. It is a New Year's resolution tool that still works in March. First release: January 1, 2027.

It is not therapy, and it is not for a crisis. If you are in danger or thinking about hurting yourself in the US, call or text 988.

## Copy one good idea

You don't have to use the whole thing. Each of these is one short file. It runs by itself, and you may take it.

| Your problem | Copy this |
|---|---|
| The same value is typed in two places | [one_home.py](examples/good-habits/one_home.py) |
| It said "saved," and it wasn't | [receipt_first.py](examples/good-habits/receipt_first.py) |
| A fix wiped out what was there before | [add_never_erase.py](examples/good-habits/add_never_erase.py) |
| It loses its place after a restart | [ask_the_file.py](examples/good-habits/ask_the_file.py) |
| The error message doesn't help | [refuse_with_a_fix.py](examples/good-habits/refuse_with_a_fix.py) |
| Running it twice makes a mess | [safe_twice.py](examples/good-habits/safe_twice.py) |
| I want to write an AI skill | [a blank skill](skills/template/SKILL.md) and [a lesson](docs/1-tutorials/make-your-first-skill.md) |
| Nobody can find anything in our docs | [triADiC](docs/TRIADIC.md), a layout that checks itself |

[See what each one prints](examples/good-habits/README.md).

## Need help with something smaller first?

This project is one door into the same house. Pick the one that fits the problem you have today. Each page takes one small problem and fixes it.

| If this is you | Try | See it work |
|---|---|---|
| "I have nine things to do and can't start one." | [Flourishing Engine](https://www.coachhype.com) | [Walkthrough](docs/2-how-to/flourishing-engine.md) |
| "My AI coder keeps forgetting my rules." | [The Antidote](https://sloppyxbaby.com) | [Walkthrough](docs/2-how-to/the-antidote.md) |
| "They read my text and said nothing." | [Rel8r](https://rel8r.me) | [Walkthrough](docs/2-how-to/rel8r.md) |
| "My character's face changes in each picture." | [Continuity Bible](https://github.com/enclave402/continuity-bible) | [Walkthrough](docs/2-how-to/continuity-bible.md) |

## Made to be easy on your brain

**Come back three days late, and it picks up at the same question.** You can skip, or stop. Talk or type, whichever is easier today.

Nothing on this page moves. Every picture has its words written out for a screen reader.

We measured the contrast, and a test fails if it drops. [What we checked, and what we haven't](ACCESSIBILITY.md).

## Privacy

Your answers stay on your computer, in a folder you choose. This project sends them nowhere. The AI assistant you pick will hear them, so check its own privacy page. What we share here is the empty system: the questions and the program, never anyone's answers.

## For developers

**The AI can forget. The program can't.** Lose the chat, open a new one, and it asks the question you left open. Each row below links to the code that does it.

![The AI can forget. The program can't. The table below says the same thing.](visual/memory.svg)

| The AI forgets | The program | Read the code |
|---|---|---|
| Which question you were on | It stays open until you answer | [flow/reply_obligations.py](./flow/reply_obligations.py) |
| The words you used | Saved word for word, with a receipt | [flow_runner.py](./flow_runner.py) |
| What you said you'd do | One list, one line for each thing | [flow/commitment_ledger.py](./flow/commitment_ledger.py) |
| What you changed | Both versions are kept | [flow/repair_amend.py](./flow/repair_amend.py) |

The longer version:

Get What You Want is a voice-first, task-oriented dialogue system that runs a daily identity practice adapted from Dan Koe's framework, by way of Ariana Pineda. A deterministic state machine owns the dialogue policy, not the language model. It tracks dialogue state against a canonical question registry, picks the next action, and hands the model a turn envelope to say. Each question becomes a durable reply obligation held in an outbox until it's answered or repaired, so an open slot survives branching answers, meta-talk and interruptions. The voice layer handles endpointing and barge-in, confirms playback, and falls back to another channel, with watchdogs on delivery and response. Late additions are amendment records against the right slot, never silent edits. Each turn carries provenance marking that separates framework from conversation, and a conformance check verifies the session log against the registry. The runner's next step is injected into context by construction, so nothing relies on the model's memory. After each check-in, commitment-to-action closure pulls out action items, reconciles them against one outstanding-items ledger, and binds each one to do now, calendar, decide or park, with approval gating, and closes it only with a receipt. Idempotent operations and cold-boot portability let any fresh agent resume from saved state alone.

This is an achievement framework, not a model wrapper. It makes no model calls and is tied to no vendor. It works best with full-duplex voice hosts, the kind you can talk over: Claude Duet, Muse Bot, ChatGPT Dots and Grok Bot. Hosts that take turns work too. [See the steps for yours, and what has been tested](hosts/README.md).

**Building your own voice app?** Your assistant already does its own listening, so it doesn't use our turn-taking code. That code is for you: when to wait, when someone has cut in, and what they really heard. Start at [the voice adapter](docs/3-reference/voice-adapter.md).

**Where it broke.** We ran a fake first day with seven simulated ADHD users. Every one hit a point where they would quit. You can read all of it. ([see it](docs/4-explanation/evidence/adhd-dry-run/README.md))

**Make it yours.** Fork it, change the questions in [ssot/registry.json](ssot/registry.json), and run `bash scripts/check-all.sh`. Keep Dan Koe's and Ariana Pineda's names on your copy.

Start with a picture: [who uses it](docs/c4/context.md), [the parts](docs/c4/parts.md), or [one turn](docs/c4/one-turn.md). Then [the map of the code](docs/3-reference/repository-map.md), [the one home for every value](ssot/README.md), and [what was decided and why](docs/arc42/decisions.md).

## How this repo is built

We assume nobody knows anything, and we have no ego about it. We also hold a high bar. Both are on purpose.

- **Four plain rules.** Say what you assume. Keep it simple. Change only what you came to change. Set a goal you can check. The rules come from [Forrest Chang's repo](https://github.com/forrestchang/andrej-karpathy-skills), which is based on Andrej Karpathy's posts about where AI coders go wrong. Karpathy did not write them and has no link to this project.
- **Docs with one place for each page.** The layout is called triADiC: Agreed, Docs, Charts. [How it works](docs/TRIADIC.md).
- **Free to use.** The license is MIT, held by Coach Hype LLC, 2026. See [LICENSE](LICENSE). The pictures in `visual/art/` have their own terms: [visual/LICENSE-ART.md](visual/LICENSE-ART.md).
- **Scanned skills.** Each `SKILL.md` here scores 0 on NVIDIA's [SkillSpector](https://github.com/NVIDIA/skillspector), version 2.14.0, checked 2026-12-28. Zero means it found nothing risky.
- **Checks you can watch.** GitHub runs the unit tests and the [test lab](lab/README.md) on each change, on Linux and Mac. [See the runs](https://github.com/enclave402/get-what-you-want/actions/workflows/lab.yml). [CONTRIBUTING.md](CONTRIBUTING.md) has the commands to run them yourself.
- **Scored in the open.** We checked this repo against five projects we admire, and wrote down where it still falls short. [The scorecard](docs/3-reference/repo-scorecard.md).

<a href="docs/TRIADIC.md"><img src="docs/triadic.svg" width="600" alt="triADiC: A is Agreed, the choices and why. D is Docs, help for a reader. C is Charts, the pictures."></a>

Want to help? Start with [CONTRIBUTING.md](CONTRIBUTING.md). You can send feedback without writing any code. Found a security problem? Read [SECURITY.md](SECURITY.md). What changed lately is in [CHANGELOG.md](CHANGELOG.md).

<img src="visual/voice-line.svg" width="800" alt="A voice drawn in rainbow bars, settling to gold">

Still here? That's the hard part done. [Start here](#start-here), or press **Star** so you can find your way back.
