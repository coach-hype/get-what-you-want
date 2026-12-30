#!/usr/bin/env python3
"""Set up this folder with one command.

What this is: one command that makes a private Python, installs the two
packages, asks four questions and saves config.json, then checks the setup.
Why it exists: typing every step by hand is easy to skip or get half right.
Benefits: the folder ends with a private Python, your own settings and a
doctor report in one run. Run it again to repair missing packages. Your saved
settings are never changed.
How to use:
  python3 scripts/setup.py
  python3 scripts/setup.py --skip-install   # ask the four questions only (for tests)
Run it with Python 3.11 or newer. An older Python gets a plain answer.
Next step: answer the four questions; the script then runs scripts/doctor.py.
"""
import argparse
import copy
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ssot import LOWEST_PYTHON  # noqa: E402

DOCTOR = ROOT / "scripts" / "doctor.py"
PERSONAL_FALLBACK = ("paths", "person", "schedule", "space", "timezone", "timezone_label")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def python_is_old(version_info):
    """True when the running Python is older than the program needs."""
    return (version_info[0], version_info[1]) < tuple(LOWEST_PYTHON)


def old_python_message(version_info):
    """Say plainly which Python is needed, like doctor says it."""
    need = ".".join(str(part) for part in LOWEST_PYTHON)
    return ("REFUSED: this is Python %d.%d. Why: the packages this needs do "
            "not run on it. Fix: install Python %s or newer, then run this "
            "command again with it." % (version_info[0], version_info[1], need))


def personal_sections():
    """The six sections only the person can answer, from ssot/loader.py."""
    try:
        from ssot.loader import PERSONAL
        return PERSONAL
    except (ImportError, SystemExit):
        return PERSONAL_FALLBACK


def venv_python(root=ROOT):
    return Path(root) / ".venv" / "bin" / "python3"


def in_own_venv(root=ROOT):
    """True when .venv runs this. Its python3 is a link to the main one, so compare folders."""
    try:
        return Path(sys.prefix).resolve() == (Path(root) / ".venv").resolve()
    except OSError:
        return False


def has_config(root=ROOT):
    """True when config.json exists, before the packages are installed."""
    return any(Path(root).glob("config.json"))


def config_path(root=ROOT):
    from ssot import loader
    return Path(root) / loader.LOCAL_CONFIG_NAME


def example_path(root=ROOT):
    from ssot import loader
    return loader.ssot_paths(Path(root))[loader.CONFIG_FILE]


def make_env(root=ROOT):
    """Make .venv when missing, then install requirements.txt into it."""
    python = venv_python(root)
    if not python.exists():
        print("Making .venv ...")
        made = subprocess.call([sys.executable, "-m", "venv", str(Path(root) / ".venv")])
        if made != 0 or not python.exists():
            print("FIX: .venv could not be made. Install Python 3.11 or newer, "
                  "then run this command again.")
            return False
    print("Installing requirements.txt ...")
    installed = subprocess.call([str(python), "-m", "pip", "install", "-q", "-r",
                                 str(Path(root) / "requirements.txt")])
    if installed != 0:
        print("FIX: pip could not install requirements.txt. Check your internet "
              "connection, then run this command again.")
        return False
    return True


def timezone_ok(name):
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(name)
    except Exception:
        return False
    return True


def timezone_label(name):
    """A short display label for the time zone."""
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        label = datetime.now(ZoneInfo(name)).strftime("%Z").strip()
    except Exception:
        label = ""
    return label or name.rsplit("/", 1)[-1]


def parse_times(text):
    """Return sorted HH:MM times, or None when any part is not a time."""
    times = [part.strip() for part in text.split(",") if part.strip()]
    if not times or any(not TIME_RE.match(part) for part in times):
        return None
    return sorted(times)


def ask_yes_no(prompt, default="yes"):
    while True:
        answer = input(prompt + " [yes/no] ").strip().lower()
        if not answer:
            answer = default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer yes or no.")


def ask_questions(example):
    """Ask four questions one at a time and return the answers."""
    name = ""
    while not name:
        name = input("Your name: ").strip()
        if not name:
            print("Please type a name.")
    default_zone = example["timezone"]
    timezone = ""
    while not timezone_ok(timezone):
        typed = input("Your time zone (for example %s) [%s]: "
                      % (default_zone, default_zone)).strip()
        timezone = typed or default_zone
        if not timezone_ok(timezone):
            print("That is not a time zone I know. Type one like %s." % default_zone)
    times = list(example["schedule"]["daytime_check_ins"])
    print("The check-in times are: " + ", ".join(times))
    if not ask_yes_no("Do these check-in times suit you?"):
        while True:
            typed = input("Type your %d check-in times, separated by commas (HH:MM, HH:MM): "
                          % len(times)).strip()
            chosen = parse_times(typed)
            if chosen and len(chosen) == len(times):
                times = chosen
                break
            print("Please type exactly %d times like 11:00, 13:30." % len(times))
    default_answers = example["paths"]["answers_dir"]
    folder = ""
    while not folder:
        typed = input("Folder for your answers [%s]: " % default_answers).strip()
        folder = typed or default_answers
    return {"name": name, "timezone": timezone, "timezone_label": timezone_label(timezone),
            "check_in_times": times, "answers_dir": folder}


def build_config(example, answers):
    """Copy the six personal sections, then put the answers in."""
    chosen = {}
    for section in personal_sections():
        chosen[section] = copy.deepcopy(example[section])
    chosen["person"]["name"] = answers["name"]
    chosen["timezone"] = answers["timezone"]
    chosen["timezone_label"] = answers["timezone_label"]
    chosen["paths"]["answers_dir"] = answers["answers_dir"]
    chosen["schedule"]["daytime_check_ins"] = list(answers["check_in_times"])
    chosen["schedule"]["evening_synthesis_after"] = answers["check_in_times"][-1]
    return chosen


def write_config(root, chosen):
    """Write config.json only when it does not exist yet."""
    path = config_path(root)
    try:
        with open(str(path), "x", encoding="utf-8") as handle:
            handle.write(json.dumps(chosen, indent=2) + "\n")
    except FileExistsError:
        return False
    return True


def main(argv=None):
    if python_is_old(sys.version_info):
        sys.exit(old_python_message(sys.version_info))
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-install", action="store_true",
                        help="skip .venv and pip; ask the four questions and save only")
    args = parser.parse_args(argv)
    if has_config(ROOT):
        if not args.skip_install and not make_env(ROOT):
            return 1
        print("config.json already exists. Your settings were not changed.")
        return 0
    if not args.skip_install:
        if not make_env(ROOT):
            return 1
        if not in_own_venv(ROOT):
            return subprocess.call([str(venv_python(ROOT)), str(Path(__file__).resolve()),
                                    "--skip-install"])
    example = json.loads(example_path(ROOT).read_text(encoding="utf-8"))
    try:
        answers = ask_questions(example)
    except EOFError:
        print("Stopped: no answer was typed. Nothing was changed.")
        return 1
    if not write_config(ROOT, build_config(example, answers)):
        print("config.json already exists. Nothing was changed.")
        return 0
    print("Saved config.json.")
    python = venv_python(ROOT)
    if not python.exists():
        python = Path(sys.executable)
    return subprocess.call([str(python), str(DOCTOR)])


if __name__ == "__main__":
    sys.exit(main())
