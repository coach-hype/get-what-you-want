# The test lab

**What this is:** a place where made-up people use a throwaway copy of this program, and code checks what really got saved.
**Why it exists:** tests of single parts all passed while the first setup command was broken for everyone. Nothing used the whole program the way a person does.
**Benefits:** you can play tomorrow, or a missed week, in seconds. No real answers are ever in reach. Every pull request gets the same fair test, in the open.
**How to use it:** run the command below. It needs no AI, no key and no money.
**One next step:** run it once before you change anything, so you know what a pass looks like.

```bash
.venv/bin/python3 lab/run.py
```

## Test your change in three steps

1. **Add a story that fails.** Copy a file in [scenarios](scenarios/) and change it to show the problem. Run the lab and see it fail.
2. **Make your change.** Run the lab again until every row says PASS.
3. **Open your pull request.** GitHub runs the same lab and shows the result on the page. You do not have to paste it.

A row that says NOT YET is a known gap. It is shown, and it does not block you. Closing one is a great first pull request.

## What is in here

| Part | Its one job | The real term |
|---|---|---|
| `scenarios/` | One made-up person's story in each file, and what must come of it | *eval task* |
| `run.py` | Plays each story in its own clean copy | *harness*, *hermetic run* |
| `Scripted` in `run.py` | Follows `SKILL.md` exactly, with no AI, to prove each story can be passed | *reference solution* |
| `Command` in `run.py` | Lets any AI with a command line take the test | *adapter* |
| `grade_turn`, `grade_end` | Check the saved files, not what the AI says it did | *outcome grading* |
| `controls.json` | Known bugs to put back. The lab must catch each one | *positive control*, *mutation testing* |
| `evidence/` | What happened in each run, word for word. Kept on your computer only | *transcript* |

The lab's settings live in the `lab` part of [ssot/config.example.json](../ssot/config.example.json). Stories point to a check-in by name, so a change to the schedule moves them too.

## Check that the lab still works

A test that can't fail proves nothing. This puts old bugs back, one at a time:

```bash
.venv/bin/python3 lab/run.py --controls
```

## Try it with a real AI

An AI can pass once by luck. So each story is played three times, and all three must pass. The term is *pass^k*.

```bash
.venv/bin/python3 lab/run.py --assistant "codex exec --skip-git-repo-check --sandbox workspace-write"
```

Swap in any command that takes a prompt last and prints a reply. This uses your own AI account and may cost money, so GitHub never runs it.

**Read the change first.** A live AI runs commands on your computer. Never point one at a stranger's pull request until you have read all of it.

If the AI stops with an error, the row says BROKEN. That is not a pass or a fail. Check your account limit first: one full run can use a lot of it.

## Keep some stories secret

If you tune the program to the stories here, they stop being a fair test. Keep a few in a folder outside this repo, and run them only at the end. The term is *held-out set*.

```bash
.venv/bin/python3 lab/run.py --scenarios ~/my-secret-stories
```

## What the lab can't tell you

- The people are made up. It never shows how a real person feels.
- It uses text. It does not hear a voice or a long silence.
- It can't prove that a reminder reached a phone.

Why it is built this way: [how we test](../docs/4-explanation/how-we-test.md).

<!-- fill **Credit:** the program adapts Dan Koe's "{{launch.article_title}}" ([letter]({{launch.letter_url}}), [X post]({{launch.x_post_url}})), via Ariana Pineda's [breakdown]({{launch.breakdown_url}}). -->
**Credit:** the program adapts Dan Koe's "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda's [breakdown](https://www.instagram.com/share/BAgcXOvWs7).
<!-- /fill -->
