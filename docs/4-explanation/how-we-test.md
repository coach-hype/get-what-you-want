# How we test, and why

**What this is:** the design of the [test lab](../../lab/README.md), and where each idea came from.
**Why it exists:** so you can judge the test, not only trust it.
**Benefits:** you can see what a pass means, what it doesn't, and which choices were ours.
**How to use it:** read the seven rules. Each one names its source.
**One next step:** run `.venv/bin/python3 lab/run.py`, then read the summary it writes.

This project was built with Claude, using methods that others have published. None of the people or companies named here made it or approved it.

## The problem

On December 30, 2026, hundreds of tests passed. The first command a new person runs still stopped with an error. Each test had skipped the install step to save time. The parts were tested. The trip was not.

## The seven rules

1. **Start small, and start whole.** One simple version of every part comes before a better version of any part. The term is *end-to-end skeleton*. Source: [Karpathy's training recipe](http://karpathy.github.io/2019/04/25/recipe/).
2. **Start from real failures.** Anthropic suggests 20 to 50 simple tasks taken from things that went wrong. We have 11. Most come from [our first simulated day](evidence/adhd-dry-run/README.md). Source: [Anthropic on agent evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents).
3. **Begin each run clean.** Every story gets its own copy, its own answers folder and its own clock. The copy leaves out the lab, so an AI can't read the test. The term is *hermetic*. Source: Anthropic, same guide.
4. **Check what was saved, not what was said.** An AI may say "logged" when nothing was. The [τ-bench](https://arxiv.org/abs/2406.12045) study checks the final data for the same reason. The term is *outcome grading*.
5. **Every try must pass.** People need this to work each day, not once. τ-bench calls this *pass^k*.
6. **Decide what a pass is first.** Each story says what must be true before it runs. A change to a story shows up in the pull request. The term is *preregistration*.
7. **Prove the test can fail.** We put eight known bugs back, and the lab must catch all eight. The term is *positive control*.

## How it stays apart

The lab may use the program. The program may never use the lab. The term is *one-way dependency*, and `tests/test_lab.py` fails if anyone breaks it.

One thing in the program did change. A dozen files each read the computer's clock, so no test could play tomorrow. Now they all ask `flow/clock.py`. The term is a *seam*: one place where a test can step in.

## How a stranger's change is tested

GitHub runs the lab on each pull request, on Linux and on a Mac. It starts with the real setup command. The result is public.

That code is not trusted. So the run gets no keys and can't write to this repo. It uses the plain `pull_request` trigger, as [GitHub's security guide](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target) advises when no secrets are needed. These checks are [free for public repos](https://docs.github.com/en/billing/concepts/product-billing/github-actions). A live AI is never run there.

## What is not done yet

- There are 11 stories, not 20.
- No AI judges tone. Code can check words and files, and nothing here checks kindness.
- One live AI passes now, after failing. On December 30, 2026, DeepSeek passed its first full run, then failed five of eleven stories in the next. It shortened a changed answer, asked during a pause, and lost an answer by asking again. We fixed those three in 3.13.2. Then it passed all eleven, three tries out of three. It can still slip. One clean run proves little.
- A smaller AI does worse. On the same day, Claude Haiku passed 7 of 11 stories, one try each. When a question was still open, it guessed what to say and did not ask the program. In 3.14.1 the instructions say to always ask, and Haiku then passed 10 of 11. It failed the crisis story, because it used its own words and that test wanted ours. We then changed the rule: the AI answers a crisis its own way, and the test checks for real help and no questions. One Haiku played every story in a row, so this proves less than a run with a fresh AI each turn.
- Codex passed the new-day story three times in a row on 3.14.3, after it had failed it on 3.14.1. It passed seven other stories once each. Its crisis story passed one try of three on 3.14.1, mostly because it kept asking if the person was safe after they said resume.
- Codex gave its own crisis message and not ours. That is now what we ask for. What this program must do is stop its questions, and the lab checks that.
- An AI may promise more than we do. DeepSeek once told a made-up person that answers "stay private". Since 3.13.1 our instructions tell it who can read them. The lab does not check for this yet.
