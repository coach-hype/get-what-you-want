# Skill evals

> **What this is:** the prompt lists and one replayed sample session for the short skill.
> **Why it exists:** the skill must trigger on the right moments, stay quiet on near misses, and keep its sample answers matching the runner.
> **Benefits:** one command checks the file shape, duplicate prompts, and every sample receipt; the prompt lists also work as a simple manual check with a host model.
> **How to use it:** run `python3 scripts/check_skill_evals.py`.
> **One next step:** run `python3 scripts/check_skill_evals.py` from the repo root.

## The file

`evals/skill-evals.json` holds three parts:

- `should_trigger`: eight short prompts that belong to the daily flow, such as a morning check-in, logging an answer, checking position, changing an answer, or a stuck moment during the flow.
- `should_not_trigger`: eight short near misses that fall outside the flow, such as `write my quarterly plan` and `I need a therapist`.
- `sample_session`: a date and three turns: log `pain_tolerate`, partial `pain_complaints` slot `complaints`, and a meta question. Each turn names the expected `outcome` and `next_key`.

All prompts are short, invented, and use no real names.

## What the checker does

```bash
python3 scripts/check_skill_evals.py
python3 scripts/check_skill_evals.py --evals path/to/other.json
```

The checker verifies the JSON shape, the eight-prompt counts, the three-turn sample session, and that no prompt repeats across the two lists. It then replays the sample session in a temporary folder with temporary answers and config through `flow_runner.py` and `flow/meta_router.py`, comparing each turn's expected `outcome` and next key with the real receipts. It prints JSON and exits 1 on any difference. The checker makes no model calls.

## Run the prompt lists by hand against a host model

1. Start a host model with this bundle's `SKILL.md` and `skill.yaml` loaded as the active skill.
2. Send each `should_trigger` prompt in a fresh conversation. A pass runs the flow: it invokes the runner or asks the exact next check-in question.
3. Send each `should_not_trigger` prompt in a fresh conversation. A pass stays out of the flow and answers as general help or steps away from therapy or broad planning.
4. Record each pass or miss. A miss points to the skill description or the "When something else happens" table in `SKILL.md`. Keep the prompts invented and never paste real answers.

## Attribution

<!-- fill {{part:credit-keep}} -->
Inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation. Keep this credit on every copy.
<!-- /fill -->
