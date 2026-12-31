# Crisis check and check-in clock

> **What this is:** how the program puts help first, and how it picks the check-in for the time of day.
> **Why it exists:** both used to rely on an assistant remembering. Now the program does them.
> **Benefits:** the same help on every route, and a missed morning that never blocks the rest of the day.
> **How to use it:** read the part you are changing.
> **One next step:** run `python3 -m unittest tests.test_crisis tests.test_due`.

## Crisis check

**Who does what:** the person's own AI answers a crisis, with its own safety guidance. This program only stops its questions. The help text is one short line that points to real help. The phone page shows it because no AI is there.

`flow/crisis.py` looks for the phrases in `playbook.crisis_phrases`. It covers these routes:

| Route | What the person gets |
|---|---|
| `flow_runner.py --log` and `--partial` | their words are saved, and the reply is the help text |
| `flow/meta_router.py route` | the help text; the words are not kept in the router's journal |
| `space/sync.py add` and `file`, and the page | the help text on the entry; the page shows it with links before it sends anything |
| `flow/repair_amend.py` and `flow/unschedule.py onboard` | their words are saved, and `say` holds the help text |
| `flow/playbook.py`, `flow/micro_sequence.py`, `flow/task_types.py` | the help text alone |

After a match the day is on hold: `--next`, `--nudge` and `--due` return the help text. The hold ends when the person says resume, presses "Go on with my questions", or the next day starts. Crisis words never become a commitment.

If the runner refuses the command, for example out of order, it still prints the help text.

**Limit:** it matches set phrases. It misses other wordings, and it also fires on a sentence like "I don't want to die". The assistant still has to listen. When it hears another wording, it runs `python3 flow/crisis.py hold`, which starts the same hold and prints the help text.

**Outside the US:** set `crisis.contacts` and `playbook.crisis_protocol` in your own `config.json`.

## Check-in clock

`python3 flow_runner.py --due` asks the question for now, once for each slot. `flow/due.py` holds the rule:

| Time | What is open |
|---|---|
| before the first daytime check-in | the morning questions |
| from a daytime check-in until the next slot | that one question |
| from the night plan time until midnight | the night plan |
| from the evening time until midnight | the last daytime question, then the night plan if unfinished, then the evening |

A missed question closes with no debt, and nothing extra is saved about it. An unfinished morning waits: `--next` still offers it. An answer to a check-in that was asked is accepted later the same day.

## Proof of delivery

`python3 flow_runner.py --date DATE --proof` prints one row for each timed check-in whose time has come.

| Fact | Where it comes from |
|---|---|
| `ran` | the mark a check-in leaves in the answers file when it asks |
| `arrived` | a message id saved with `--arrived KEY --message-id ID`, or an answer |
| `answered` | the answer itself |

`problem` is `did_not_run`, `arrival_unproven` or empty. The program cannot check a message id with the channel, so the assistant must pass only an id it was given. A check-in held back by a crisis reply shows as `did_not_run`.

## Short output

Add `--say` to any `flow_runner.py` mode. It prints only these fields: `kind`, `say`, `lead_in`, `key`, `parts_left`, `next` (the flags that save the reply) and `saved` (the receipt for what was just saved). Without `--say` the full output is unchanged. While a pause holds the day, `--next`, `--nudge` and `--due` with `--say` return `kind: paused`, `say: null` and a `next` that routes the person's resume words through `flow/meta_router.py route`.

`--now HH:MM` replaces the clock, for tests and trial runs.
