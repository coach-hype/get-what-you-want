# Six good habits, one short file each

**What this is:** the ideas this project is built on, each shrunk to a file you can read in a minute.
**Why it exists:** the full-size code has a lot going on. Here there is one idea at a time.
**Benefits:** each file needs only Python, prints something you can see, and is free to copy.
**How to use it:** find your problem, run the file, then change it and run it again.
**One next step:** run `python3 examples/good-habits/one_home.py`.

The output on this page is real. The page is built by running each file.

## The same value is typed in two places

[one_home.py](one_home.py): keep each value in one place, behind one function.

```text
Today we serve tea.
2 cups of tea, please.
```

At full size: [ssot/loader.py](../../ssot/loader.py)

## It said "saved," and it wasn't

[receipt_first.py](receipt_first.py): write, read it back, and only then say so.

```text
saved, receipt a20ecbaa
```

At full size: [flow_runner.py](../../flow_runner.py)

## A fix wiped out what was there before

[add_never_erase.py](add_never_erase.py): a correction is a new line. The old line stays.

```text
now:  Walk every morning
kept: [('goal', 'Run a marathon'), ('goal', 'Walk every morning')]
```

At full size: [flow/repair_amend.py](../../flow/repair_amend.py)

## It loses its place after a restart

[ask_the_file.py](ask_the_file.py): work out where you are from the record, not from memory.

```text
next: wake up
next: drink water
```

At full size: [flow_runner.py](../../flow_runner.py)

## The error message doesn't help

[refuse_with_a_fix.py](refuse_with_a_fix.py): say what failed, why, and the one fix.

```text
booked sat
REFUSED: cannot book 'someday'. Why: days off are on the weekend. Fix: use one of sat, sun.
```

At full size: [flow_runner.py](../../flow_runner.py)

## Running it twice makes a mess

[safe_twice.py](safe_twice.py): the second run finds the first and stops.

```text
added
already there
1 item on the list
```

At full size: [flow/reply_obligations.py](../../flow/reply_obligations.py)

## Two more to copy

- A blank skill: [skills/template](../../skills/template/SKILL.md), with [a lesson](../../docs/1-tutorials/make-your-first-skill.md).
- A docs layout that checks itself: [triADiC Governance](../../docs/TRIADIC.md), with [the steps](../../docs/2-how-to/use-triadic-in-your-project.md).
