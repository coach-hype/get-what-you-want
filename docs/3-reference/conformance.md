# Session conformance check

**What this is:** a read-only check in `flow/conformance.py` that compares one day's answers file and reply receipts with `ssot/registry.json`.

**Why it exists:** a session can look finished while a registry question has no logged answer and no deliberate skip, and nothing else shows which questions were asked and filed.

**Benefits:** one command reports questions asked in receipt order, the registry order, answers filed, and missing keys. A deliberate `--skip` passes as `skipped`, and only an unanswered question with no skip fails.

**How to use it:** run `python3 flow/conformance.py --answers-dir DIR --date YYYY-MM-DD` and read the JSON report.

**One next step:** fix the named missing keys with `python3 flow_runner.py --date YYYY-MM-DD --next`.

## Attribution

<!-- fill {{part:credit-inspired}} -->
This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.
<!-- /fill -->

## What it reads

- `answers-DATE.md` in the answers folder, parsed with `reply_obligations.parse_answer_blocks`.
- `.reply-obligations/receipts.json` in the answers folder, for that date's `turn` and `commit` receipts.

The check never writes files. A missing answers file means every registry key is missing. A missing receipts file means `asked` is empty.

## The report

```bash
python3 flow/conformance.py --answers-dir DIR --date 2026-12-27
```

The JSON object carries `ok`, `command` (`conformance`), `date`, and:

- `asked` — question actions in the envelopes of that date's `turn`/`commit` receipts, ordered by each receipt's `sequence`, each key once.
- `registry_order` — every key in registry order.
- `filed` — one entry per key with a `log` or `skip` block. Status is `logged` or `skipped`; a later log of a skipped key makes it `logged`.
- `missing` — every registry key that is neither logged nor skipped.
- `next_step` — one plain sentence naming the next command.

`ok` is true only when `missing` is empty. When `ok` is false, the command prints the JSON, then one stderr line:

```text
REFUSED: no answer and no skip for KEY. Why: a deliberate skip passes, and a registry question with no logged answer and no skip does not. Fix: python3 flow_runner.py --date DATE --next
```

It exits 0 when `ok` is true and 1 otherwise.

## Verification

```bash
python3 -m unittest tests.test_conformance -v
```

Worker isolation applies: tests use fresh synthetic temporary answers folders and never read live answers.
