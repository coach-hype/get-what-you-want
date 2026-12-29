#!/usr/bin/env python3
"""Doctor: is this setup ready, and if not, what is the one fix?

What this is: a check of the whole setup, from Python to the last check-in.
Why it exists: a check-in can fail for days with nobody told.
Benefits: every problem comes with one fix, in plain words. It starts on an old
Python too, so the first thing that goes wrong still gets a useful answer.
How to use:
  python3 scripts/doctor.py
  python3 scripts/doctor.py --jobs FILE   FILE holds your assistant's own list of scheduled jobs
  python3 scripts/doctor.py --json        the same answers for a program
Each line starts with OK, CHECK (a person has to look) or FIX (it will not work).
It exits 1 when there is a FIX. It never prints an answer, and it asks the test
question in a throwaway folder.
Next step: do the first FIX, then run it again.
"""
import argparse
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ssot import LOWEST_PYTHON  # noqa: E402

OK, CHECK, FIX = "OK", "CHECK", "FIX"
LOOK_BACK_DAYS = 2
RUNNER = ROOT / "flow_runner.py"


def row(name, state, found, fix=None):
    return {"name": name, "state": state, "found": found, "fix": fix}


def run(*command, **more):
    try:
        return subprocess.run([str(part) for part in command], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=60, **more)
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(command, 1, "", str(error))


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else "it printed nothing"


def own_python():
    """This folder's Python when it has one, else the one running now."""
    own = ROOT / ".venv" / "bin" / "python3"
    return own if own.exists() else Path(sys.executable)


def check_python(python):
    need = ".".join(map(str, LOWEST_PYTHON))
    got = run(python, "-c", "import sys; print('%d.%d' % sys.version_info[:2])")
    version = got.stdout.strip()
    if got.returncode or tuple(map(int, version.split("."))) < LOWEST_PYTHON:
        return row("Python", FIX, "this is Python " + (version or "unknown"),
                   "install Python " + need + " or newer, then follow step 1 of INSTALL.md with it")
    return row("Python", OK, "Python " + version)


def check_packages(python):
    pins = re.findall(r"^([\w-]+)==(\S+)", (ROOT / "requirements.txt").read_text(encoding="utf-8"), re.M)
    code = ("import importlib.metadata as m, sys\n"
            "for name in sys.argv[1:]:\n"
            "    try: print(m.version(name))\n"
            "    except m.PackageNotFoundError: print('missing')")
    got = run(python, "-c", code, *[name for name, _version in pins]).stdout.split()
    wrong = [name + " is " + (have if have == "missing" else have + ", not " + want)
             for (name, want), have in zip(pins, got) if have != want]
    if wrong or len(got) != len(pins):
        found = "; ".join(wrong) or "they could not be read"
        if not (ROOT / ".venv").exists():
            return row("Packages", FIX, found, "do step 1 of INSTALL.md, which makes a private Python for this folder")
        return row("Packages", FIX, found,
                   shlex.quote(str(python)) + " -m pip install -r " + shlex.quote(str(ROOT / "requirements.txt")))
    return row("Packages", OK, ", ".join(name + " " + version for name, version in pins))


def check_settings(loader):
    """Return (rows, config). Config is None when it does not load."""
    try:
        config = loader.load_config()
    except loader.SsotError as error:
        text, _, fix = str(error).partition(" Fix: ")
        return [row("Settings", FIX, text, fix)], None
    path = loader.config_path()
    shipped = loader.ssot_paths()[loader.CONFIG_FILE]
    if path == shipped:
        return [row("Settings", FIX, "these are the made-up example settings",
                    "copy ssot/config.example.json to config.json, then put in your name, time zone, "
                    "times and answers folder")], config
    example = loader.load_config(shipped)
    rows = [row("Settings", OK, "version " + config.bundle_version)]
    if config.person.name == example.person.name:
        rows = [row("Settings", CHECK, "the name is still the example name", "set person.name in config.json")]
    return rows, config


def check_answers(folder):
    if not folder.exists():
        parent = next(p for p in folder.parents if p.exists())
        if parent.is_dir() and os.access(str(parent), os.W_OK):
            return row("Answers folder", OK, "it will be made at the first answer")
        return row("Answers folder", FIX, "it cannot be made in " + str(parent),
                   "set paths.answers_dir in config.json to a folder you can write to")
    try:
        with tempfile.TemporaryFile(dir=str(folder)):
            pass
    except OSError as error:
        return row("Answers folder", FIX, "it cannot be written to: " + str(error.strerror),
                   "set paths.answers_dir in config.json to a folder you can write to")
    if stat.S_IMODE(folder.stat().st_mode) & 0o077:
        return row("Answers folder", CHECK, "other accounts on this computer may be able to open it",
                   "chmod 700 " + shlex.quote(str(folder)))
    return row("Answers folder", OK, "only you can open it")


def check_question(python):
    with tempfile.TemporaryDirectory() as made_up:
        got = run(python, RUNNER, "--due", "--say",
                  env=dict(os.environ, GET_WHAT_YOU_WANT_ANSWERS_DIR=made_up))
    try:
        kind = json.loads(got.stdout)["kind"]
    except (ValueError, KeyError):
        return row("Check-in", FIX, last_line(got.stderr), "do what that line says, then run this again")
    return row("Check-in", OK, "a trial check-in works" if kind == "ask" else "it runs; nothing is due now")


def check_schedule(python, jobs):
    """Read this computer's crontab, and the assistant's own list when given."""
    how = "run " + shlex.quote(str(python)) + " scripts/install_scheduler.py and use what it prints"
    lines = [line for line in run("crontab", "-l").stdout.splitlines()
             if RUNNER.name in line and not line.lstrip().startswith("#")]
    text = "\n".join(lines) if jobs is None else jobs
    if any("--nudge" in part for part in (text, *lines)):
        return row("Schedule", FIX, "a scheduled job uses the old command", how)
    if jobs is None:
        if lines:
            return row("Schedule", CHECK, str(len(lines)) + " jobs on this computer; they print and do not message you",
                       "let your assistant hold the schedule, so there is one sender")
        return row("Schedule", CHECK, "this program cannot see your assistant's schedule",
                   "ask your assistant to save its list of scheduled jobs to a file, "
                   "then run this with --jobs FILE")
    spec = run(python, ROOT / "scripts" / "install_scheduler.py")
    if spec.returncode:
        return row("Schedule", FIX, last_line(spec.stderr), "do what that line says, then run this again")
    wanted = [entry for entry in json.loads(spec.stdout)["spec"]["entries"] if entry["cron"]]
    missing = [entry["name"] for entry in wanted
               if entry["name"] not in jobs or not (entry["time"] in jobs or entry["cron"] in jobs)]
    if missing:
        return row("Schedule", FIX, "missing or at another time: " + ", ".join(missing), how)
    if lines:
        return row("Schedule", FIX, "this computer and your assistant both send check-ins",
                   "take the " + RUNNER.name + " lines out with crontab -e")
    return row("Schedule", OK, str(len(wanted)) + " timed check-ins")


def check_delivery(python, folder, today):
    """Look only from the first check-in that ran, so a new setup is not a failure."""
    rows = []
    for back in range(LOOK_BACK_DAYS, -1, -1):
        date = (today - timedelta(days=back)).isoformat()
        if not (folder / ("answers-" + date + ".md")).exists() and not rows:
            continue
        got = run(python, RUNNER, "--date", date, "--proof")
        if got.returncode:
            return row("Delivery", FIX, last_line(got.stderr), "do what that line says, then run this again")
        for item in json.loads(got.stdout)["check_ins"]:
            if rows or item["ran"]:
                rows.append(dict(item, date=date))
    if not rows:
        return row("Delivery", CHECK, "no timed check-in has run in the last few days",
                   "wait for the next one, then run this again")
    last = rows[-1]
    when = last["date"] + " " + last["time"]
    if last["problem"] == "did_not_run":
        return row("Delivery", FIX, "the check-in at " + when + " did not run",
                   "ask your assistant to look at its scheduled jobs")
    if last["problem"]:
        return row("Delivery", CHECK, "the check-in at " + when + " ran; nothing proves it reached you",
                   "ask the person whether they got it")
    return row("Delivery", OK, "the check-in at " + when + " arrived")


def inside(python, jobs):
    """The checks that need the packages. Runs under this folder's Python."""
    sys.path.insert(0, str(ROOT / "flow"))
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from ssot import loader
    rows, config = check_settings(loader)
    if config is None:
        return rows
    now = datetime.now(ZoneInfo(config.timezone))
    rows.append(row("Time zone", OK, "it is " + now.strftime("%H:%M") + " in " + config.timezone))
    folder = Path(os.environ.get("GET_WHAT_YOU_WANT_ANSWERS_DIR") or config.paths.answers_dir).expanduser()
    return rows + [check_answers(folder), check_question(python), check_schedule(python, jobs),
                   check_delivery(python, folder, now.date())]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jobs", metavar="FILE", help="your assistant's own list of scheduled jobs")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.jobs and not Path(args.jobs).is_file():
        sys.exit("REFUSED: there is no file " + args.jobs + ". Why: --jobs reads your assistant's list. "
                 "Fix: save the list to a file and pass its path.")
    if args.inside:
        jobs = Path(args.jobs).read_text(encoding="utf-8") if args.jobs else None
        print(json.dumps(inside(Path(sys.executable), jobs)))
        return 0
    python = own_python()
    rows = [check_python(python)]
    if rows[-1]["state"] == OK:
        rows.append(check_packages(python))
    if rows[-1]["state"] == OK:
        more = ["--jobs", args.jobs] if args.jobs else []
        got = run(python, Path(__file__).resolve(), "--inside", *more)
        try:
            rows += json.loads(got.stdout)
        except ValueError:
            rows.append(row("Program", FIX, last_line(got.stderr), "download this folder again"))
    bad = [item for item in rows if item["state"] == FIX]
    if args.json:
        print(json.dumps({"ok": not bad, "checks": rows}, indent=2))
    else:
        for item in rows:
            print("{:<6}{}: {}".format(item["state"], item["name"], item["found"]))
            if item["fix"]:
                print("      Fix: " + item["fix"])
        print("\n" + ("Do the first FIX, then run this again." if bad else "Nothing is broken."))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
