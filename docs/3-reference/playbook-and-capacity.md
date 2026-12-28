# Playbook and capacity mode

> **What this is:** the low-dopamine playbook, capacity mode, help log, and skill installer commands in one place.
> **Why it exists:** a live model cannot hold the whole playbook, and a low day calls for shorter talk and a longer pause.
> **Benefits:** one state block at a time, the crisis reply first, a mode the person chooses, and installed skill copies that stay fresh.
> **How to use it:** run one command below when a moment calls for it.
> **One next step:** run `python3 flow/playbook.py check` to scan the spoken strings.

## Playbook

```bash
python3 flow/playbook.py block --state STATE_ID --text-file FILE
python3 flow/playbook.py check
```

`block` prints one state block and its fitting interventions, or the crisis protocol alone when the person's words hold a crisis phrase. Code picks the block; the model does not hold the whole playbook. In `LIGHT` or `MINIMUM` mode the rest and shrinking-task interventions come first. `check` scans every framework-authored spoken string in the SSOT and exits 1 with the path, phrase, and replacements when a banned word appears.

Read [the reference playbook](../../references/low-dopamine-playbook.md) to learn why an intervention works, never during a live turn.

## Capacity mode

```bash
python3 flow/capacity.py current
python3 flow/capacity.py offer --state STATE_ID --confidence C
python3 flow/capacity.py set --mode LIGHT --confirmed yes
```

The mode is `FULL`, `LIGHT`, `MINIMUM`, or `REST`. Offers come from the SSOT step map and cut-off. A mode change waits for the person's yes, and `REST` is set only when the person asks for it in their own words. The mode returns to `FULL` at the first check-in of the next day. Lower modes shorten the assistant's own talk and lengthen the voice wait; the six check-ins keep their exact registry wording in every mode.

## Help log

```bash
python3 flow/intervention_log.py record --state STATE_ID --intervention-id ID --response ACCEPTED --outcome HONEST_START_WIN --checkin-slot 1 --confirmed yes
python3 flow/intervention_log.py summary
```

`record` saves one validated help event after the person's yes, through `flow/store.py`. `summary` prints counts by state, intervention, slot, and outcome.

## Install the skill

```bash
python3 scripts/install_skill.py
python3 scripts/install_skill.py --check
```

The installer reads `install.skill_dirs` from the loaded configuration, expands `~`, copies `SKILL.md`, `skill.yaml`, and `references/` into each folder, and writes `BUNDLE_DIR` with this bundle's path and a newline. It creates a missing folder and touches nothing else in it. Each file is replaced in one step. A second run changes nothing. `--check` writes nothing and exits 1 with one `Fix:` naming each folder whose copy differs or is missing. With an empty list it prints `ok` and `no install folders are listed`.

## Attribution

Inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation. Keep this credit on every copy.
