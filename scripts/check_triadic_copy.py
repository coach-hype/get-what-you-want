#!/usr/bin/env python3
"""Notice when this project's copy of the triADiC rule has drifted.

What this is: a check of docs/TRIADIC.md and docs/triadic.svg.
Why it exists: the rule is kept in one place and published here, and a copy
goes stale without anyone noticing.
Benefits: it works in a fresh clone, where the original is not at hand.
How to use it: `python3 scripts/check_triadic_copy.py` compares the copy with
the fingerprint written in it. Add the folder that holds the original to
compare with that too, or name it once with `git config triadic.source FOLDER`.
Add `--update` to copy the rule over again.
One next step: run `python3 scripts/check_triadic_copy.py`.
"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE, PICTURE = "TRIADIC.md", "triadic.svg"
# The parts every copy shares. The examples and commands may differ.
SHARED = ("3 letters, 3 words, 3 questions", "Five rules")
LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
STAMP = re.compile(r"Fingerprint: `([0-9a-f]+)`")


def sections(text):
    """Return the shared sections by heading, with links as plain words.

    A link in the original may lead to a page that is not published.
    """
    found = {}
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        heading, _, body = part.partition("\n")
        if heading in SHARED:
            found[heading] = LINK.sub(r"\1", body.strip())
    if set(found) != set(SHARED):
        raise ValueError(f"needs the headings {', '.join(SHARED)}")
    return found


def fingerprint(folder):
    """Return one short code for the shared sections and the picture."""
    shared = sections((folder / PAGE).read_text("utf-8"))
    joined = "\n".join(shared[name] for name in SHARED).encode("utf-8")
    return hashlib.sha256(joined + (folder / PICTURE).read_bytes()).hexdigest()[:16]


def update(docs, source):
    """Copy the shared parts from the original and write the new fingerprint."""
    text = (docs / PAGE).read_text("utf-8")
    ours, theirs = sections(text), sections((source / PAGE).read_text("utf-8"))
    for name in SHARED:
        text = text.replace(ours[name], theirs[name])
    (docs / PICTURE).write_bytes((source / PICTURE).read_bytes())
    (docs / PAGE).write_text(text, "utf-8")
    text = STAMP.sub(f"Fingerprint: `{fingerprint(docs)}`", text)
    (docs / PAGE).write_text(text, "utf-8")


def main(argv):
    """Compare, and say what to run when something differs."""
    docs = ROOT / "docs"
    named = [arg for arg in argv if arg != "--update"] or subprocess.run(
        ["git", "config", "--get", "triadic.source"], cwd=ROOT,
        capture_output=True, text=True).stdout.splitlines()
    source = Path(named[0]).expanduser() if named else None
    if "--update" in argv:
        if source is None:
            print("Name the folder that holds the original. Fix: add it to the command.")
            return 1
        update(docs, source)
    stamp = STAMP.search((docs / PAGE).read_text("utf-8"))
    now = fingerprint(docs)
    if stamp is None or stamp[1] != now:
        print(f"docs/{PAGE}: the rule or its picture was edited here. Fix: undo that. "
              "The rule is changed in the original, then copied with --update.")
        return 1
    if source is None:
        print("the copy matches its fingerprint (original not at hand)")
        return 0
    if fingerprint(source) != now:
        print(f"docs/{PAGE}: the original has changed. Fix: run "
              f"python3 scripts/check_triadic_copy.py {source} --update")
        return 1
    print("the copy matches the original")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
