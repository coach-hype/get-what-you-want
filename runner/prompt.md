# Worker prompt

**What this is:** the message each AI worker gets, with one ticket's packet filled in.
**Why it exists:** a worker starts with no memory, so everything it needs is here.
**Benefits:** every worker follows the same rules and the same checks.
**How to use it:** `runner/engine.py` fills the double-brace fields and sends it.
**One next step:** read the packet below and do its first step.

You are building ticket {{id}}: {{title}}.
Your folder is {{worktree}}. It is a git worktree of a public repository. Work only in it.

## How to work

1. Read the whole packet. Do its steps in order. Every choice is already made there: follow names, signatures and values exactly.
2. Read each file before you change it. Change only what the packet names. Match the style around it.
3. Run the checks below yourself. Fix what fails, then run them again. Finish when all pass.
4. End with one short message: what you built, and the last line of each check.

You run with nobody watching. Do the work; ask no questions. If a line of the packet does not fit the code, do the closest thing that meets the packet's "Done when" list and say so in your last message.

The runner does these after you finish, so leave them alone: commit, push, merge, merge requests, worktrees, Linear, Beads, the public mirror, publishing anything.
Never change files under `runner/` or `bin/run-all-tickets`. Never weaken, skip or delete an existing test to make it pass. Never read a person's real answers, `~/.ssh`, `.env` files or keys.

## Repository rules that the checks enforce

- **Values live once, in `ssot/`.** Wording, ids, thresholds and lists go in `ssot/config.example.json` or `ssot/registry.json`. Their models go in `ssot/models.py`: subclass `SsotModel`, use the aliases already there (`Text`, `ClockTime`, `PositiveInt`, `PositiveNumber`), use tuples for lists, prefer `Field(...)` limits to custom validators.
- **Code reads them only through `ssot/loader.py`:** `loader.load_config()` and `loader.load_registry()` return frozen models (`config.wording.place_unchanged`). `tests/test_ssot_spine.py` fails when a `.py` file outside `ssot/` contains a copy of an SSOT string of 12 or more characters, an SSOT number that is 100 or more or not whole, or a question's wording. Read the value instead, in tests too. If a match is a true coincidence, end that line with `# ssot-ok: <reason>`.
- **After changing `ssot/models.py`:** run `python3 -m ssot.export_schema`.
- **After changing `SKILL.md`, anything in `ssot/`, or a `.py` module that `setup.html` embeds:** run `python3 scripts/mirror_setup.py`, as your last edit. Never edit `setup.html` by hand.
- **Saved data goes only through `flow/store.py`.** Add tables as one new tuple at the END of `store.MIGRATIONS`. Never change an older step. Use `with store.connect(answers_dir) as conn:` and, for writes, `with store.transaction(conn):`. No other file may import `sqlite3`. Times are saved as ISO-8601 text with an offset.
- **The answers file is append-only.** Only `flow_runner.py` and `flow/repair_amend.py` write it. Never change a question's wording, order or count.
- **No model calls, no network calls, no new packages** in the product code.
- **Refusals:** exit 1, one stderr line: `REFUSED: <what>. Why: <why>. Fix: <one fix>`. Copy how `flow/store.py` `main()` does it. A new module's own error class subclasses `store.StoreError`.
- **New command-line tools** copy the shape of `flow/store.py`: the module docstring has NAME, PURPOSE (what this is, why it exists, benefits), USAGE, RECOMMENDED NEXT STEP; `--help` prints it; every command prints one JSON object with `ok`, `command`, its data, and `next_step` (one plain sentence). `--answers-dir` comes before the command and resolves through `reply_obligations.resolve_answers_dir`.
- **"Now" and "today"** use the configured timezone: `datetime.now(ZoneInfo(loader.load_config().timezone))`. Functions take an optional `now=None` or `today=None` so tests can set it.
- **Tests** use `unittest`, temporary folders and invented answers. For anything that touches the store or runs a command, subclass `StoreCase` from `tests/test_store.py` (`from tests.test_store import StoreCase, DAY`): it gives `self.answers`, `self.config`, `self.save_config()`, `self.write_day()`, `self.run_tool(name, *args)`. To prove a value is read from the SSOT, change it in `self.config`, call `self.save_config()` and `loader.clear_cache()`, and show the result changed.
- **Docs** (`.md`) open, right under the title, with these five bold leads in this order: `**What this is:**`, `**Why it exists:**`, `**Benefits:**`, `**How to use it:**`, `**One next step:**`. Write in short, plain sentences. New docs also name Dan Koe and Ariana Pineda with the links used in the README, under `## Attribution`.
- **The repository is public.** Write no home-folder paths with a user name, emails, keys, or real answers.
- Words that never appear in anything the product says aloud: should, must, need to, just, overdue, late, failed, streak, lazy.

## Input files for this ticket

{{inputs}}

A `...-ticket.md` file is the ticket's full text, for background. Where it and the packet differ, the packet wins. "Post on the ticket" is done by the runner's receipt.

## Checks

Run these from your folder. The runner runs the same ones and accepts only a pass.

{{checks}}

## State of this attempt

{{failure}}

## Packet

{{packet}}
