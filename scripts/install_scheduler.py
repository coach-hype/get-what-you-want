#!/usr/bin/env python3
"""Generate the Get What You Want schedule spec. Dry-run by default.

What this is: the scheduler installer for the Get What You Want flow.
Why it exists: the six daytime interrupts and the night-before plan only
happen if something fires at the scheduled times, and a script must never
silently install cron entries on a person's machine or in their assistant.
So this script generates a complete, inspectable schedule spec (JSON)
plus step-by-step instructions, and installs nothing itself. The agent
or person reading the spec creates the entries with their own scheduler
(the assistant's own scheduled jobs, crontab, launchd, systemd timers, ...).
How to use:
  install_scheduler.py [--config PATH] [--write-spec PATH] [--apply]
  --config     config.json to read (default: ../config.json if it exists,
               else ../ssot/config.example.json next to this bundle; schedule
               times and timezone come from config, counts from ssot/registry.json)
  --write-spec also write the spec JSON to PATH (the only write this
               script ever makes, and only when explicitly asked)
  --apply      accepted for compatibility with SKILL.md's one-command
               wording, but still installs nothing: it prints the spec
               and the exact steps to apply it. No silent install, ever.
Next step: read the printed instructions, create the entries, then verify
one entry exists and fires the exact prompt in the spec.
Attribution: adapted from Dan Koe, "How to fix your entire life in 1 day",
via Ariana Pineda; see SKILL.md / questions.json _about.
Portable: Python 3 + requirements.txt, LLM-agnostic.
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

BUNDLE_DIR = Path(__file__).resolve().parent.parent
for _folder in (BUNDLE_DIR / "flow", BUNDLE_DIR):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import registry as registry_mod  # noqa: E402
from ssot import loader  # noqa: E402


def refuse(msg):
    sys.exit(f"REFUSED: {msg}")


def find_python():
    """This folder's own Python, else the one running now. Proved to work."""
    own = BUNDLE_DIR / ".venv" / "bin" / "python3"
    python = own if own.exists() else Path(sys.executable)
    check = subprocess.run([str(python), "-c", "import pydantic, rapidfuzz"],
                           capture_output=True, text=True)
    if check.returncode:
        refuse(f"{python} is missing a package the check-ins need. Why: every scheduled "
               f"check-in would fail. Fix: {shlex.quote(str(python))} -m pip install -r "
               f"{shlex.quote(str(BUNDLE_DIR / 'requirements.txt'))}")
    return python


def cron_expr(hhmm, day_field="*"):
    hour, minute = hhmm.split(":")
    return f"{int(minute)} {int(hour)} * * {day_field}"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", help="path to config.json "
                    "(default: ../config.json, else ../ssot/config.example.json)")
    ap.add_argument("--write-spec", metavar="PATH",
                    help="also write the generated spec JSON to PATH")
    ap.add_argument("--apply", action="store_true",
                    help="print apply instructions (still installs nothing; "
                         "no silent install)")
    a = ap.parse_args()

    try:
        config, config_path = registry_mod.load_config(BUNDLE_DIR, a.config)
    except registry_mod.RegistryError as e:
        refuse(str(e))

    name = config["person"]["name"]
    host = config["person"]["host"]
    try:
        reg = registry_mod.load_registry(BUNDLE_DIR)
        sched = registry_mod.schedule_config(config, reg)
    except registry_mod.RegistryError as e:
        refuse(str(e))
    tz_name = sched["timezone"]
    daytime = sched["daytime_check_ins"]
    daytime_keys = []
    for phase in reg["phases"]:
        if phase["phase"] == "daytime":
            daytime_keys = [q["key"] for q in phase["questions"]]
    night_before = sched["night_before"]
    evening_after = sched["evening_synthesis_after"]
    morning = sched["morning_excavation"]

    paths = config["paths"]
    skill_dir = BUNDLE_DIR  # where this script sits, so it is never a guess
    answers_dir = Path(paths["answers_dir"]).expanduser()
    python = shlex.quote(str(find_python()))
    runner = shlex.quote(str(skill_dir / "flow_runner.py"))
    failed = config["replies"]["checkin_failed"]
    space_slug = config["space"]["slug"]

    cron_days = {"sun": 0, "mon": 1, "tue": 2, "wed": 3,
                 "thu": 4, "fri": 5, "sat": 6}
    day_off_info = None
    try:
        if (BUNDLE_DIR / "flow/unschedule.py").exists():
            import unschedule  # noqa: E402
            opened = unschedule.open_season(answers_dir)
            if opened is not None:
                day_off = config["unschedule"]["day_off"]
                day_off_info = {
                    "weekday": opened["season"].day_off,
                    "time": day_off["standby_line_time"],
                }
    except Exception:
        day_off_info = None
    if day_off_info is not None:
        off_number = cron_days[day_off_info["weekday"]]
        day_field = ",".join(str(day) for day in range(7) if day != off_number)
    else:
        day_field = "*"

    # Config is the schedule SSOT now; the runner reads the same values, so
    # there is no config-vs-question drift warning to emit.
    warnings = []

    def prompt_for(kind, hhmm=None, key=None):
        base = (f"Get What You Want {kind} for {name} (host: {host}). "
                f"Read SKILL.md in {skill_dir}. Run: {python} {runner} "
                f"--due --say. It reads the clock and picks the check-in for now. "
                f"If kind is quiet, stay quiet. If kind is crisis, say its words "
                f"and nothing else. If the command fails, say this once today and "
                f"nothing technical: {failed} "
                f"When the host returns a message id for the question you sent, run "
                f"{python} {runner} --date DATE --arrived KEY --message-id ID. Never "
                f"make up an id. "
                f"Ask only the exact question it prints, one at a time, full "
                f"sentence, never shorthand and never invented. Log the "
                f"verbatim answer with the runner (--partial per slot for "
                f"multi-part questions, then --log); the answers file in "
                f"{answers_dir} is the sole source of truth and the runner "
                f"hash receipt is the confirmation. Space mirror"
                + (f" ({space_slug})" if space_slug else "")
                + " is optional and may lag; never block logging on it. "
                  "No Dropbox state_patch is part of logging.")
        if kind == "daytime interrupt":
            base += (f" This is the {hhmm} interrupt ({key}). An unfinished "
                     f"morning waits quietly.")
        elif kind == "night-before plan":
            base += (" Ask NB1-NB4 in order; each receipt names the next one; "
                     "plan_date is tomorrow in " + tz_name + ".")
        elif kind == "evening synthesis":
            base += (" Ask EVE1-EVE7 in order; each receipt names the next one, "
                     f"after the {evening_after} daytime interrupt.")
        elif kind == "morning excavation":
            base += (" Ask M01-M13 in order; each receipt names the next one, "
                     "first thing, before other agenda.")
        elif kind == "day off":
            base += (" This is the day off; say the standby line it prints "
                     "once. No check-in question runs today.")
        return base

    entries = []
    if morning == "first_thing":
        entries.append({
            "name": "get-what-you-want-morning-excavation",
            "kind": "morning_excavation",
            "trigger": "first_chat_of_day",
            "time": None,
            "cron": None,
            "timezone": tz_name,
            "prompt": prompt_for("morning excavation"),
        })
    else:
        entries.append({
            "name": "get-what-you-want-morning-excavation",
            "kind": "morning_excavation",
            "trigger": "cron",
            "time": morning,
            "cron": cron_expr(morning, day_field),
            "timezone": tz_name,
            "prompt": prompt_for("morning excavation"),
        })
    for hhmm, key in zip(daytime, daytime_keys):
        entries.append({
            "name": f"get-what-you-want-{key}",
            "kind": "daytime_interrupt",
            "question_key": key,
            "trigger": "cron",
            "time": hhmm,
            "cron": cron_expr(hhmm, day_field),
            "timezone": tz_name,
            "prompt": prompt_for("daytime interrupt", hhmm, key),
        })
    entries.append({
        "name": "get-what-you-want-night-before",
        "kind": "night_before",
        "trigger": "cron",
        "time": night_before,
        "cron": cron_expr(night_before, day_field),
        "timezone": tz_name,
        "prompt": prompt_for("night-before plan"),
    })
    entries.append({
        "name": "get-what-you-want-evening-synthesis",
        "kind": "evening_synthesis",
        "trigger": "after_daytime_" + daytime_keys[-1].split("_")[-1],
        "time": evening_after,
        "cron": None,
        "timezone": tz_name,
        "prompt": prompt_for("evening synthesis"),
    })
    if day_off_info is not None:
        off_number = cron_days[day_off_info["weekday"]]
        entries.append({
            "name": "get-what-you-want-day-off",
            "kind": "day_off",
            "trigger": "cron",
            "time": day_off_info["time"],
            "cron": cron_expr(day_off_info["time"], str(off_number)),
            "timezone": tz_name,
            "prompt": prompt_for("day off"),
        })

    settings = f"GET_WHAT_YOU_WANT_ANSWERS_DIR={shlex.quote(str(answers_dir))} "
    if a.config or os.environ.get(loader.CONFIG_ENV):
        settings += f"{loader.CONFIG_ENV}={shlex.quote(str(Path(config_path).resolve()))} "
    crontab_lines = [f"CRON_TZ={tz_name}",
                     "# Get What You Want nudges (generated spec; review before installing)"]
    for e in entries:
        if e["cron"]:
            # Cron reads a bare % as the end of the command.
            command = (f"{settings}{python} {runner} --due").replace("%", r"\%")
            crontab_lines.append(f"{e['cron']} {command} # {e['name']}")

    spec = {
        "bundle_version": config["bundle_version"],
        "person": name,
        "host": host,
        "timezone": tz_name,
        "skill_dir": str(skill_dir),
        "answers_dir": str(answers_dir),
        "space_slug": space_slug,
        "logging_model": "one-leg: answers file sole source of truth; "
                         "Space mirror optional/may lag; no Dropbox patch",
        "entries": entries,
        "crontab_block": "\n".join(crontab_lines) + "\n",
        "warnings": warnings,
    }

    instructions = [
        "Nothing was installed. This script never installs silently.",
        "In your assistant (Claude Duet, ChatGPT Dots, Grok Bot, Muse Bot or another "
        "that can schedule): create one scheduled job per entry with trigger=cron, using "
        "its name, cron expression, timezone, and prompt verbatim. "
        "first_chat_of_day and after_daytime_2100 entries are behavior rules "
        "for the agent, not cron jobs; record them in the skill/heartbeat "
        "instructions instead.",
        "Plain crontab alternative: review spec.crontab_block, then add it "
        "with `crontab -e` yourself. Note a bare crontab nudge only prints "
        "the question to stdout; it does not message the person. The assistant's "
        "own scheduled job is the one that actually asks. Mac cron ignores "
        "CRON_TZ and uses the Mac's own time zone.",
        "Keep one sender. Remove older check-in jobs once these work.",
        f"At the end of a day, run `{python} {runner} --date DATE --proof` to see "
        "which check-ins ran, arrived and were answered.",
        "Safe to re-run: generating the spec is idempotent. Before creating "
        "entries, check for existing jobs with the same names and update "
        "them instead of duplicating.",
        f"Verify after applying: list the created jobs, confirm "
        f"{sum(1 for e in entries if e['cron'])} cron entries in {tz_name}, "
        f"and run `{python} {runner} --due` once by hand.",
    ]
    if day_off_info is not None:
        instructions.append(
            f"Day off ({day_off_info['weekday']}): the timed entries leave "
            f"that weekday out, and get-what-you-want-day-off fires at "
            f"{day_off_info['time']} on that weekday with the standby line."
        )
    if warnings:
        instructions.append("Resolve every warning in spec.warnings before applying.")

    wrote = None
    if a.write_spec:
        out = Path(a.write_spec).expanduser()
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(spec, indent=2) + "\n")
        except OSError as e:
            refuse(f"cannot write spec to {out} (error: {e}). Why: --write-spec "
                   f"is the only write this script makes and it failed. "
                   f"Fix: choose a writable path and re-run.")
        wrote = str(out)

    print(json.dumps({
        "installed": False,
        "dry_run": True,
        "apply_requested": bool(a.apply),
        "config": str(config_path),
        "wrote_spec": wrote,
        "spec": spec,
        "instructions": instructions,
    }, indent=2))


if __name__ == "__main__":
    main()
