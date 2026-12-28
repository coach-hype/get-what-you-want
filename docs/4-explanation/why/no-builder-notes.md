# Why builder notes stay out of spoken lines

**What this is:** the reason for the two fields, and for no parentheses in spoken words.
**Why it exists:** notes written for builders were once read aloud to people.
**Benefits:** a note can be as long as you like and nobody has to hear it.
**How to use it:** put the listener's words in `spoken` and your note in `builder_note`.
**One next step:** move your note, then run `python3 scripts/check_spoken_copy.py`.

## The plain version

The assistant reads every spoken line out loud, exactly as written. It cannot tell which words are meant for you and which are meant for it. So each line has two fields. The program only ever gets `spoken`.

Parentheses are a common sign of a note slipping into speech. Say it as a full sentence, or move it.

## The research, word for word

From the [simulated ADHD dry run](../evidence/adhd-dry-run/README.md), finding 6:

> 6. Builder notes are read out loud to the person (7 of 7, severity 2 to 3)

> - "Where does each non-negotiable go in tomorrow's blocks? (Muse proposes; Oliver confirms by voice)". Also "(Fiore Unschedule)".

## Source

Oliver's design call, 2026-12-28. What each part is: [anatomy of this repo](../anatomy-of-this-repo.md).
