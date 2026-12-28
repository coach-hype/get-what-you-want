# triADiC Governance

**What this is:** one rule for where every document in a project goes.
**Why it exists:** nobody should have to remember, or guess, where something was written down.
**Benefits:** a person or a model finds any page by asking 3 questions.
**How to use it:** take steps 1, 2, 3 below, save the file in that folder, then run `python3 scripts/triadic.py`.
**One next step:** run `python3 scripts/triadic.py`.

![triADiC: A is Agreed, D is Docs, C is Charts](triadic.svg)

## 3 letters, 3 words, 3 questions

The three parts hide in the name, tri-**A**-**D**-i-**C**, and their order is the order of the steps.

| Step | Letter | Say | From | Question | Folder |
|---|---|---|---|---|---|
| **1** | **A** | Agreed | arc42 | Is it a choice, a limit or a risk? | `docs/arc42/` |
| **2** | **D** | Docs | Diátaxis | Is it help for a reader, in words? | one of the four below |
| **3** | **C** | Charts | C4 | Is it drawn? | `docs/c4/` |

One rule keeps them apart: **if it's drawn, it's a Chart**, whatever it is about.

For step 2, pick by what the reader says:

| The reader says | Folder |
|---|---|
| "Teach me, step by step" | `docs/1-tutorials/` |
| "I need to get this done" | `docs/2-how-to/` |
| "What exactly is this?" | `docs/3-reference/` |
| "Help me understand the idea" | `docs/4-explanation/` |

## One example of each

| File | What is in it |
|---|---|
| [arc42/one-front-door.md](arc42/one-front-door.md) | the choice, the reason, the date |
| [1-tutorials/first-check-in.md](1-tutorials/first-check-in.md) | a first run from start to finish |
| [2-how-to/copy-a-good-habit.md](2-how-to/copy-a-good-habit.md) | the steps for that one job |
| [3-reference/store.md](3-reference/store.md) | every database command and what it does |
| [4-explanation/aim-and-principles.md](4-explanation/aim-and-principles.md) | the ideas behind the choices |
| [c4/parts.md](c4/parts.md) | a diagram of the parts and how they talk |

## Five rules

1. One file, one job. If it does two, split it.
2. A choice we made goes in arc42. An idea to understand goes in explanation.
3. Each fact is written once. Link to it; do not copy it.
4. Make a folder when its first file arrives, not before.
5. Every page opens with the four answers of the Amnesiac Protocol, as this one does.

## The opening lines

The four answers of the Amnesiac Protocol are for a reader who remembers nothing: what this is, why it exists, how to use it, and the next step. This project adds a fifth line, the benefits. A test checks all five.

## What is not typed by hand

`docs/README.md`, the list of every page, is written by `scripts/triadic.py`. The folder already says what kind of page it is, and the first heading already says its title, so no labels are typed at the top of a file.

There is no second list to keep up, and no empty folder.

## Where this page comes from

This is a published copy. The maintainer keeps the original of the triADiC rule outside this project, and changes are made there first. The three questions, the five rules and the picture match it; the examples are this project's own. Fingerprint: `f70d4aa362fbaef8`

`python3 scripts/check_triadic_copy.py` fails if the copy was edited by hand.

## Use it in your own project

It is three files, and nothing to install. [This page shows how](2-how-to/use-triadic-in-your-project.md).

The three ideas it borrows from are [arc42](https://arc42.org/overview), [Diátaxis](https://diataxis.fr) and [C4](https://c4model.com).
