# Your first check-in

**What this is:** a lesson. You will ask, answer, get something wrong on purpose, and find your place again.
**Why it exists:** a few minutes of doing it teaches more than an hour of reading about it.
**Benefits:** you will know how the whole thing works, and your real answers are never touched.
**How to use it:** paste each command in order, in the same terminal window.
**One next step:** do step 1.

You need this folder open in a terminal, set up as in [Start here](../../README.md#start-here).

## 1. Make a practice folder

```bash
export GET_WHAT_YOU_WANT_ANSWERS_DIR="$(mktemp -d)"
```

Everything you do now goes in that empty folder.

## 2. Get the question

```bash
python3 flow_runner.py --date 2027-01-01 --next
```

A lot of text comes out. It is for the assistant. Find the line that starts with `"next_question"`. That is the one sentence your assistant would say aloud.

## 3. Answer it

```bash
echo "A kitchen I can't cook in." > "$GET_WHAT_YOU_WANT_ANSWERS_DIR/said.txt"
python3 flow_runner.py --date 2027-01-01 --log pain_tolerate --answer-file "$GET_WHAT_YOU_WANT_ANSWERS_DIR/said.txt"
```

Look for `"logged"` and `"answer_sha256"`. The second one is your receipt, a fingerprint of your exact words.

## 4. Get told no

The next question has several parts. Try to finish it without answering any:

```bash
python3 flow_runner.py --date 2027-01-01 --log pain_complaints
```

You get `REFUSED`, what is missing, and `Fix:`. The question stays open.

## 5. Forget everything

Pretend a brand new assistant just walked in. Ask where things stand:

```bash
python3 flow_runner.py --date 2027-01-01 --next
```

It is still on the second question. Nobody told it. It read the folder.

## What you just learned

The program holds the question, the order and the record. You and the assistant only have to talk. [One turn, as a picture](../c4/one-turn.md) shows the same thing.

When you are done, run `unset GET_WHAT_YOU_WANT_ANSWERS_DIR`. Then [make your first skill](make-your-first-skill.md).
