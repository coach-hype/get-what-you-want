# One front door, and the rest in one folder

**What this is:** the choice to keep one program at the top of the project and put the other eighteen in `flow/`.
**Why it exists:** nineteen loose files at the top hid the one a newcomer needs.
**Benefits:** you open the project and see where to start.
**How to use it:** run `flow_runner.py` from the main folder. The other tools are `flow/NAME.py`.
**One next step:** see [the parts as a picture](../c4/parts.md).

**Chosen:** 2026-12-28.

**Why `flow_runner.py` stayed at the top:** schedules, notes and older skill copies already call it by that path, and they still work.

**Why there are no stand-in files for the other names:** eighteen stand-ins would put the clutter straight back.

**What it costs:** an older installed copy of the skill still says `python3 store.py`, which now stops with "can't open file". To catch that, `flow_runner.py --next` warns when an installed copy is out of date and names the one command that updates it.
