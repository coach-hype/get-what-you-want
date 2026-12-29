#!/usr/bin/env python3
"""Pointer block: a few lines that tell an assistant where this program is.

What this is: it adds one marked block to a file your assistant reads every
time, such as AGENTS.md or CLAUDE.md, and can take it out again.
Why it exists: replacing that file would wipe out the person's own rules.
Benefits: your words stay byte for byte. Running it twice changes nothing.
How to use:
  python3 scripts/pointer_block.py show           print the block, to paste into settings
  python3 scripts/pointer_block.py add FILE       add it, or bring it up to date
  python3 scripts/pointer_block.py remove FILE    put the file back as it was
Next step: start a new chat and say "check in".
"""
import argparse
import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "pointer-block.txt"
START, END = b"<!-- get-what-you-want:start -->", b"<!-- get-what-you-want:end -->"


def block():
    own = ROOT / ".venv" / "bin" / "python3"
    python = own if own.exists() else Path(sys.executable)
    runner = shlex.quote(str(python)) + " " + shlex.quote(str(ROOT / "flow_runner.py"))
    text = TEMPLATE.read_text(encoding="utf-8")
    text = text[text.index(START.decode()):text.index(END.decode())] + END.decode()
    return text.replace("{folder}", str(ROOT)).replace("{runner}", runner)


def split(raw, path):
    """(before, had a block, after). A blank line we added goes with the block."""
    if raw.count(START) != raw.count(END) or raw.count(START) > 1 or raw.find(END) < raw.find(START):
        sys.exit(f"REFUSED: the marks in {path} are damaged. Why: a guess could delete your own words. "
                 f"Fix: open it, delete the lines from get-what-you-want:start to get-what-you-want:end, "
                 f"and run this again.")
    if START not in raw:
        return raw, False, b""
    before, rest = raw.split(START)
    _old, after = rest.split(END)
    return before.removesuffix(b"\n"), True, after.removeprefix(b"\n")


def change(path, add):
    if not path.is_file():
        sys.exit(f"REFUSED: there is no file {path}. Why: this only adds to a file you already have. "
                 f"Fix: make the file, or run show and paste the block yourself.")
    raw = path.read_bytes()
    before, had, after = split(raw, path)
    new = before + (b"\n" + block().encode("utf-8") + b"\n" if add else b"") + after
    if new == raw:
        return "nothing_to_change"
    path.write_bytes(new)
    return ("updated" if had else "added") if add else "removed"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("show", "add", "remove"))
    parser.add_argument("file", nargs="?")
    args = parser.parse_args()
    if args.action == "show":
        print(block())
        return
    if not args.file:
        parser.error("name the file your assistant reads")
    path = Path(args.file).expanduser()
    print(json.dumps({"file": str(path), "result": change(path, args.action == "add")}, indent=2))


if __name__ == "__main__":
    main()
