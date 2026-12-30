#!/usr/bin/env python3
"""Export every day's answers into one private Markdown file.

What this is: a small exporter that copies every answers-YYYY-MM-DD.md file,
oldest first and word for word, into one new Markdown file.
Why it exists: people need a readable copy of their own words without the
program touching their answers folder or opening its database.
Benefits: reading changes nothing in the answers folder, and an existing file
is never overwritten. The new file is readable only by you (mode 0600).
How to use:
  python3 scripts/my_answers.py export --to FILE
The answers folder comes from GET_WHAT_YOU_WANT_ANSWERS_DIR when set, else
paths.answers_dir in config.json (or the shipped example settings).
Next step: open FILE to read your exported answers.
"""
import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ssot import loader  # noqa: E402

ANSWER_FILE_RE = re.compile(r"^answers-(\d{4}-\d{2}-\d{2})\.md$")


def refuse(message):
    sys.exit("REFUSED: " + message)


def answers_folder():
    env_dir = os.environ.get("GET_WHAT_YOU_WANT_ANSWERS_DIR")
    if env_dir:
        return Path(env_dir).expanduser()
    try:
        config = loader.load_config()
    except loader.SsotError as error:
        refuse(str(error))
    configured = config.paths.answers_dir
    if not configured:
        refuse("no answers folder configured. Why: the exporter needs the "
               "folder holding your answers files. Fix: set "
               "GET_WHAT_YOU_WANT_ANSWERS_DIR or paths.answers_dir in config.json.")
    return Path(configured).expanduser()


def answer_files(folder):
    if not folder.is_dir():
        refuse(f"answers folder not found: {folder}. Why: there are no "
               "answers files to export. Fix: check paths.answers_dir or "
               "GET_WHAT_YOU_WANT_ANSWERS_DIR.")
    days = []
    for path in folder.iterdir():
        match = ANSWER_FILE_RE.match(path.name)
        if match and path.is_file():
            days.append((match.group(1), path))
    return [path for _day, path in sorted(days, key=lambda item: item[0])]


def export(destination):
    if os.path.lexists(str(destination)):
        refuse(f"{destination} already exists. Why: export never overwrites "
               "an existing file. Fix: choose a different FILE name.")
    folder = answers_folder()
    files = answer_files(folder)
    if not files:
        refuse(f"no answers to export in {folder}. Why: there are no "
               "answers-YYYY-MM-DD.md files yet. Fix: save an answer first.")
    parts = []
    for path in files:
        data = path.read_bytes()
        if not data.endswith(b"\n"):
            data += b"\n"
        parts.append(data)
    content = b"\n".join(parts)
    try:
        fd = os.open(str(destination), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        refuse(f"{destination} already exists. Why: export never overwrites "
               "an existing file. Fix: choose a different FILE name.")
    except OSError as error:
        refuse(f"cannot write {destination} (error: {error}). Why: the export "
               "file could not be created. Fix: choose a folder you can write "
               "to, then run it again.")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
        os.chmod(str(destination), 0o600)
    except OSError as error:
        refuse(f"cannot write {destination} (error: {error}). Why: the export "
               "file could not be saved. Fix: choose a folder you can write "
               "to, then run it again.")
    print(f"Exported {len(parts)} day(s) to {destination}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    export_parser = commands.add_parser("export", help="write every day's answers to a new file")
    export_parser.add_argument("--to", required=True, metavar="FILE",
                               help="new Markdown file to write; must not exist")
    args = parser.parse_args(argv)
    if args.command == "export":
        export(Path(args.to).expanduser())


if __name__ == "__main__":
    main()
