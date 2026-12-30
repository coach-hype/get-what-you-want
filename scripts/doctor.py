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
Each line starts with OK, CHECK (a person has to look), FIX (it will not work)
or Later (expected on day one). It exits 1 when there is a FIX. It never prints
an answer, and it asks the test question in a throwaway folder.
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

OK, CHECK, FIX, LATER = "OK", "CHECK", "FIX", "Later"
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


def load_wording():
    """Read doctor wording from the SSOT, or None before its packages load."""
    try:
        from ssot import loader
        shipped = loader.ssot_paths()[loader.CONFIG_FILE]
        return loader.load_config(shipped).doctor
    except (Exception, SystemExit):
        return None


def check_python(python, wording=None):
    need = ".".join(map(str, LOWEST_PYTHON))
    got = run(python, "-c", "import sys; print('%d.%d' % sys.version_info[:2])")
    version = got.stdout.strip()
    label = wording.labels.python if wording else "Python"
    if got.returncode or tuple(map(int, version.split("."))) < LOWEST_PYTHON:
        found = (wording.lines.python_too_old.format(version=version or "unknown")
                 if wording else "this is Python " + (version or "unknown"))
        fix = (wording.lines.python_fix.format(need=need)
               if wording else "install Python " + need + " or newer, then follow step 1 of INSTALL.md with it")
        return row(label, FIX, found, fix)
    found = wording.lines.python_ok.format(version=version) if wording else "Python " + version
    return row(label, OK, found)


def check_packages(python, wording=None):
    label = wording.labels.packages if wording else "Packages"
    pins = re.findall(r"^([\w-]+)==(\S+)", (ROOT / "requirements.txt").read_text(encoding="utf-8"), re.M)
    code = ("import importlib.metadata as m, sys\n"
            "for name in sys.argv[1:]:\n"
            "    try: print(m.version(name))\n"
            "    except m.PackageNotFoundError: print('missing')")
    got = run(python, "-c", code, *[name for name, _version in pins]).stdout.split()
    wrong = [name + " is " + (have if have == "missing" else have + ", not " + want)
             for (name, want), have in zip(pins, got) if have != want]
    if wrong or len(got) != len(pins):
        found = "; ".join(wrong) or (
            wording.lines.packages_unread if wording else "they could not be read")  # ssot-ok: before packages load
        if not (ROOT / ".venv").exists():
            fix = (wording.lines.packages_fix_no_venv if wording
                   else "do step 1 of INSTALL.md, which makes a private Python for this folder")  # ssot-ok: before packages load
            return row(label, FIX, found, fix)
        if wording:
            fix = wording.lines.packages_fix_pip.format(
                python=shlex.quote(str(python)),
                requirements=shlex.quote(str(ROOT / "requirements.txt")))
        else:
            fix = (shlex.quote(str(python)) + " -m pip install -r "
                   + shlex.quote(str(ROOT / "requirements.txt")))
        return row(label, FIX, found, fix)
    return row(label, OK, ", ".join(name + " " + version for name, version in pins))


def check_settings(loader, wording):
    """Return (rows, config). Config is None when it does not load."""
    try:
        config = loader.load_config()
    except loader.SsotError as error:
        text, _, fix = str(error).partition(" Fix: ")
        return [row(wording.labels.settings, FIX, text, fix)], None
    path = loader.config_path()
    shipped = loader.ssot_paths()[loader.CONFIG_FILE]
    if path == shipped:
        return [row(wording.labels.settings, FIX, wording.lines.settings_example,
                    wording.lines.settings_example_fix)], config
    return [row(wording.labels.settings, OK,
                wording.lines.settings_ok.format(version=config.bundle_version))], config


def check_answers(folder, wording):
    if not folder.exists():
        parent = next(p for p in folder.parents if p.exists())
        if parent.is_dir() and os.access(str(parent), os.W_OK):
            return row(wording.labels.answers_folder, OK, wording.lines.answers_will_make)
        return row(wording.labels.answers_folder, FIX,
                   wording.lines.answers_cannot_make.format(parent=str(parent)),
                   wording.lines.answers_write_fix)
    try:
        with tempfile.TemporaryFile(dir=str(folder)):
            pass
    except OSError as error:
        return row(wording.labels.answers_folder, FIX,
                   wording.lines.answers_cannot_write.format(error=str(error.strerror)),
                   wording.lines.answers_write_fix)
    if stat.S_IMODE(folder.stat().st_mode) & 0o077:
        return row(wording.labels.answers_folder, CHECK,
                   wording.lines.answers_open_warning,
                   wording.lines.answers_chmod_fix.format(folder=shlex.quote(str(folder))))
    return row(wording.labels.answers_folder, OK, wording.lines.answers_private_ok)


def check_question(python, wording):
    with tempfile.TemporaryDirectory() as made_up:
        got = run(python, RUNNER, "--due", "--say",
                  env=dict(os.environ, GET_WHAT_YOU_WANT_ANSWERS_DIR=made_up))
    try:
        kind = json.loads(got.stdout)["kind"]
    except (ValueError, KeyError):
        return row(wording.labels.check_in, FIX, last_line(got.stderr), wording.lines.retry_fix)
    return row(wording.labels.check_in, OK,
               wording.lines.check_in_trial_ok if kind == "ask" else wording.lines.check_in_nothing_due)


def check_schedule(python, jobs, ever_ran, wording):
    """Read this computer's crontab, and the assistant's own list when given."""
    how = wording.lines.schedule_how.format(python=shlex.quote(str(python)))
    lines = [line for line in run("crontab", "-l").stdout.splitlines()
             if RUNNER.name in line and not line.lstrip().startswith("#")]
    text = "\n".join(lines) if jobs is None else jobs
    if any("--nudge" in part for part in (text, *lines)):
        return row(wording.labels.schedule, FIX, wording.lines.schedule_old_command, how)
    if jobs is None:
        if lines:
            return row(wording.labels.schedule, CHECK,
                       wording.lines.schedule_local_jobs.format(count=len(lines)),
                       wording.lines.schedule_local_jobs_fix)
        if not ever_ran:
            return row(wording.labels.schedule, LATER, wording.lines.schedule_later)
        return row(wording.labels.schedule, CHECK, wording.lines.schedule_not_visible,
                   wording.lines.schedule_not_visible_fix)
    spec = run(python, ROOT / "scripts" / "install_scheduler.py")
    if spec.returncode:
        return row(wording.labels.schedule, FIX, last_line(spec.stderr), wording.lines.retry_fix)
    wanted = [entry for entry in json.loads(spec.stdout)["spec"]["entries"] if entry["cron"]]
    missing = [entry["name"] for entry in wanted
               if entry["name"] not in jobs or not (entry["time"] in jobs or entry["cron"] in jobs)]
    if missing:
        return row(wording.labels.schedule, FIX,
                   wording.lines.schedule_missing.format(names=", ".join(missing)), how)
    if lines:
        return row(wording.labels.schedule, FIX, wording.lines.schedule_both_send,
                   wording.lines.schedule_both_send_fix.format(runner=RUNNER.name))
    return row(wording.labels.schedule, OK,
               wording.lines.schedule_ok.format(count=len(wanted)))


def check_delivery(python, folder, today, ever_ran, wording):
    """Look only from the first check-in that ran, so a new setup is not a failure."""
    rows = []
    for back in range(LOOK_BACK_DAYS, -1, -1):
        date = (today - timedelta(days=back)).isoformat()
        if not (folder / ("answers-" + date + ".md")).exists() and not rows:
            continue
        got = run(python, RUNNER, "--date", date, "--proof")
        if got.returncode:
            return row(wording.labels.delivery, FIX, last_line(got.stderr), wording.lines.retry_fix)
        for item in json.loads(got.stdout)["check_ins"]:
            if rows or item["ran"]:
                rows.append(dict(item, date=date))
    if not rows:
        if not ever_ran:
            return row(wording.labels.delivery, LATER, wording.lines.delivery_later)
        return row(wording.labels.delivery, CHECK, wording.lines.delivery_no_run_recent,
                   wording.lines.delivery_no_run_recent_fix)
    last = rows[-1]
    when = last["date"] + " " + last["time"]
    if last["problem"] == "did_not_run":
        return row(wording.labels.delivery, FIX,
                   wording.lines.delivery_did_not_run.format(when=when),
                   wording.lines.delivery_did_not_run_fix)
    if last["problem"]:
        return row(wording.labels.delivery, CHECK,
                   wording.lines.delivery_unproven.format(when=when),
                   wording.lines.delivery_unproven_fix)
    return row(wording.labels.delivery, OK, wording.lines.delivery_arrived.format(when=when))


def inside(python, jobs):
    """The checks that need the packages. Runs under this folder's Python."""
    sys.path.insert(0, str(ROOT / "flow"))
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from ssot import loader
    shipped = loader.ssot_paths()[loader.CONFIG_FILE]
    wording = loader.load_config(shipped).doctor
    rows, config = check_settings(loader, wording)
    if config is None:
        return rows
    now = datetime.now(ZoneInfo(config.timezone))
    rows.append(row(wording.labels.time_zone, OK,
                    wording.lines.time_zone_ok.format(time=now.strftime("%H:%M"),
                                                       zone=config.timezone)))
    folder = Path(os.environ.get("GET_WHAT_YOU_WANT_ANSWERS_DIR") or config.paths.answers_dir).expanduser()
    ever_ran = any(folder.glob("answers-*.md"))
    return rows + [check_answers(folder, wording), check_question(python, wording),
                   check_schedule(python, jobs, ever_ran, wording),
                   check_delivery(python, folder, now.date(), ever_ran, wording)]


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
    wording = load_wording()
    python = own_python()
    rows = [check_python(python, wording)]
    if rows[-1]["state"] == OK:
        rows.append(check_packages(python, wording))
    if rows[-1]["state"] == OK:
        more = ["--jobs", args.jobs] if args.jobs else []
        got = run(python, Path(__file__).resolve(), "--inside", *more)
        try:
            rows += json.loads(got.stdout)
        except ValueError:
            rows.append(row(wording.labels.program if wording else "Program", FIX,
                            last_line(got.stderr),
                            wording.lines.program_fix if wording else "download this folder again"))  # ssot-ok: before packages load
    bad = [item for item in rows if item["state"] == FIX]
    if args.json:
        print(json.dumps({"ok": not bad, "checks": rows}, indent=2))
    else:
        for item in rows:
            print("{:<6}{}: {}".format(item["state"], item["name"], item["found"]))
            if item["fix"]:
                print("      Fix: " + item["fix"])
        fix_first = (wording.lines.summary_fix_first if wording
                     else "Do the first FIX, then run this again.")  # ssot-ok: before packages load
        nothing_broken = (wording.lines.summary_nothing_broken if wording
                          else "Nothing is broken.")  # ssot-ok: before packages load
        print("\n" + (fix_first if bad else nothing_broken))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
