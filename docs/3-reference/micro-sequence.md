# Micro-sequence

**What this is:** one tiny step at a time from a stalled item or a stuck moment, held in your local store beside your answers files.

**Why it exists:** a stalled item or a voiced "I'm stuck" calls for one small move. A reminder adds pressure; a tiny offer gives a way to begin.

**Benefits:**

- One offer rides on an existing check-in, with no extra notice or counter.
- The host model proposes a short plan and code checks the step count and minutes.
- The person hears only the current step, never the whole list.
- Finishing the first step stamps an honest start on the ledger item and counts as a full win.

**How to use it:** run the command for the step you are on and read its JSON reply.

**One next step:** run `python3 flow/micro_sequence.py evaluate --date DATE --question-key KEY --text-file FILE` on the current check-in.

```bash
python3 flow/micro_sequence.py evaluate --date DATE --question-key KEY --text-file FILE
python3 flow/micro_sequence.py respond --date DATE --question-key KEY --decision yes
python3 flow/micro_sequence.py plan --goal TEXT --steps-file FILE --item-id ID --confirmed yes
python3 flow/micro_sequence.py next --plan-id P
python3 flow/micro_sequence.py done --plan-id P
```

Every command prints JSON with `ok`, `command`, its data, and `next_step`. Put `--answers-dir DIR` before the command to point at another answers folder.

`evaluate` checks the triggers in order and returns the first that fires: a stalled ledger item with no offer at this check-in, a stuck phrase in the words, a response pause above the latency trigger, a dictation stall ratio at or above its trigger, or a low capacity mode with an item and no high-demand quadrant. A crisis phrase returns only the crisis protocol. With a trigger the output carries one `say` line and the playbook's `intervention_id`. With no trigger, `trigger` is null and there is no `say`.

`respond` records a yes or no to the check-in's offer. A no returns the playbook's zero-pressure line and leaves the ledger item alone. A yes returns the shrink line.

`plan` reads a JSON list of `{"action", "minutes"}` made by the host model, refuses a plan without a yes, outside the step count or minute limits, or with an empty action, and saves it. It returns only step 1. `next` returns the first step not done with the action-lock line, never the steps after it. `done` marks that step done; on step 1 it calls `commitment_ledger.honest_start` for the plan's item, adds an `honest_start` event, moves the item back to open, and returns the win line with `honest_start_win: true`. No points or tokens are awarded.

## Four feelings it listens for

`emotion_intercept` in the SSOT lists the words for shutdown, shame, brain fog and overwhelm, checked in that order after crisis words. Everyday sentences such as "I ate too much" do not count.

The scheduled check-ins still run after a shutdown. The assistant asks nothing else in that chat, and never promises silence.

Triggers, limits, and every spoken line live under `micro_sequence` in the SSOT config and are read through `ssot/loader.py`.

## Attribution

<!-- fill {{part:credit-keep}} -->
Inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation. Keep this credit on every copy.
<!-- /fill -->
