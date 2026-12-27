#!/usr/bin/env python3
"""Generate the Get What You Want schedule spec. Dry-run by default.

What this is: the scheduler installer for the Get What You Want flow.
Why it exists: the six daytime interrupts and the night-before plan only
happen if something fires at the scheduled times, and a script must never
silently install cron entries on a person's machine or in their Muse.
So this script generates a complete, inspectable schedule spec (JSON)
plus step-by-step instructions, and installs nothing itself. The agent
or person reading the spec creates the entries with their own scheduler
(Muse cron tools, crontab, launchd, systemd timers, ...).
How to use:
  install_scheduler.py [--config PATH] [--write-spec PATH] [--apply]
  --config     config.json to read (default: ../config.json if it exists,
               else ../config.example.json next to this bundle)
  --write-spec also write the spec JSON to PATH (the only write this
               script ever makes, and only when explicitly asked)
  --apply      accepted for compatibility with SKILL.md's one-command
               wording, but still installs nothing: it prints the spec
               and the exact steps to apply it. No silent install, ever.
Next step: read the printed instructions, create the entries, then verify
one entry exists and fires the exact prompt in the spec.
Attribution: adapted from Dan Koe, "How to fix your entire life in 1 day",
via Ariana Pineda; see SKILL.md / questions.json _about.
Portable: Python 3 stdlib only, LLM-agnostic.
"""
import argparse
import json
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

BUNDLE_DIR = Path(__file__).resolve().parent.parent
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

# Daytime question keys in canonical order (questions.json SSOT). Times
# come from config; keys stay aligned with questions.json, and a mismatch
# between config times and questions.json scheduled times is warned about.
DAYTIME_KEYS = ["day_1100", "day_1330", "day_1515", "day_1700", "day_1930", "day_2100"]


def refuse(msg):
    sys.exit(f"REFUSED: {msg}")


def load_json(path, what):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        refuse(f"{what} not found: {path}. Why: the schedule spec is generated "
               f"from config, never guessed. Fix: copy config.example.json to "
               f"config.json in {BUNDLE_DIR}, edit it, and re-run.")
    except (OSError, json.JSONDecodeError) as e:
        refuse(f"cannot read {what} {path} (error: {e}). Why: a malformed config "
               f"would generate a wrong schedule. Fix: correct the JSON and re-run.")


def check_time(value, field):
    if not isinstance(value, str) or not TIME_RE.match(value):
        refuse(f"config field {field} must be HH:MM 24h, got {value!r}. "
               f"Why: cron expressions are built from these times. "
               f"Fix: set {field} to a time like \"11:00\" and re-run.")
    return value


def cron_expr(hhmm):
    hour, minute = hhmm.split(":")
    return f"{int(minute)} {int(hour)} * * *"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", help="path to config.json "
                    "(default: ../config.json, else ../config.example.json)")
    ap.add_argument("--write-spec", metavar="PATH",
                    help="also write the generated spec JSON to PATH")
    ap.add_argument("--apply", action="store_true",
                    help="print apply instructions (still installs nothing; "
                         "no silent install)")
    a = ap.parse_args()

    if a.config:
        config_path = Path(a.config).expanduser()
    elif (BUNDLE_DIR / "config.json").exists():
        config_path = BUNDLE_DIR / "config.json"
    else:
        config_path = BUNDLE_DIR / "config.example.json"
    config = load_json(config_path, "config")

    person = config.get("person", {})
    name = person.get("name") or "the user"
    host = person.get("host") or "the host"
    tz_name = config.get("timezone", "America/New_York")
    try:
        ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as e:
        refuse(f"config timezone {tz_name!r} is not a known IANA timezone ({e}). "
               f"Why: schedule entries must fire in the person's timezone. "
               f"Fix: set timezone to a name like \"America/New_York\" and re-run.")

    schedule = config.get("schedule", {})
    daytime = schedule.get("daytime_check_ins", [])
    if not isinstance(daytime, list) or len(daytime) != len(DAYTIME_KEYS):
        refuse(f"config schedule.daytime_check_ins must list exactly "
               f"{len(DAYTIME_KEYS)} HH:MM times, got {daytime!r}. Why: there are "
               f"six daytime interrupt questions in questions.json. "
               f"Fix: list six times in order and re-run.")
    daytime = [check_time(t, "schedule.daytime_check_ins") for t in daytime]
    night_before = check_time(schedule.get("night_before", "20:45"),
                              "schedule.night_before")
    evening_after = check_time(schedule.get("evening_synthesis_after", "21:00"),
                               "schedule.evening_synthesis_after")
    morning = schedule.get("morning_excavation", "first_thing")

    paths = config.get("paths", {})
    skill_dir = Path(paths.get("skill_dir",
                       "~/workspace/custom-skills/get-what-you-want-flow")).expanduser()
    answers_dir = Path(paths.get("answers_dir",
                         "~/workspace/daily-questions")).expanduser()
    python = paths.get("python", "python3")
    runner = skill_dir / "flow_runner.py"
    space_slug = config.get("space", {}).get("slug")

    # Cross-check config times against questions.json (SSOT) when present.
    warnings = []
    questions_path = BUNDLE_DIR / "questions.json"
    if questions_path.exists():
        data = load_json(questions_path, "questions.json")
        ssot_times = []
        for phase in data.get("phases", []):
            if phase.get("phase") == "daytime":
                for q in phase.get("questions", []):
                    m = re.match(r"(\d{2}:\d{2})", q.get("scheduled", ""))
                    ssot_times.append(m.group(1) if m else None)
        if ssot_times and ssot_times != daytime:
            warnings.append(
                f"config daytime times {daytime} differ from questions.json "
                f"scheduled times {ssot_times}; questions.json is the SSOT and "
                f"the runner does not read config, so entries will fire at "
                f"config times while questions still say {ssot_times}. "
                f"Align them before applying.")
    else:
        warnings.append(f"questions.json not found in {BUNDLE_DIR}; "
                        f"config times were not cross-checked against the SSOT.")
    if tz_name != "America/New_York":
        warnings.append(
            f"config timezone is {tz_name}, but flow_runner.py and questions.json "
            f"hardcode America/New_York (ET); entries will fire in {tz_name} "
            f"while the runner dates/times answers in ET. Align before applying.")

    def prompt_for(kind, hhmm=None, key=None):
        base = (f"Get What You Want {kind} for {name} (host: {host}). "
                f"Read SKILL.md in {skill_dir}. Run: {python} {runner} "
                f"--date <today in {tz_name}, YYYY-MM-DD> --next. "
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
            base += (f" This is the {hhmm} interrupt ({key}); if the current "
                     f"question was already nudged or answered, do not repeat it.")
        elif kind == "night-before plan":
            base += (" Ask NB1-NB4 in order (--phase night_before); "
                     "plan_date is tomorrow in " + tz_name + ".")
        elif kind == "evening synthesis":
            base += (" Ask EVE1-EVE7 in order (--phase evening_synthesis), "
                     "after the 21:00 daytime interrupt.")
        elif kind == "morning excavation":
            base += (" Ask M01-M13 in order (--phase morning_excavation), "
                     "first thing, before other agenda.")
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
        check_time(morning, "schedule.morning_excavation")
        entries.append({
            "name": "get-what-you-want-morning-excavation",
            "kind": "morning_excavation",
            "trigger": "cron",
            "time": morning,
            "cron": cron_expr(morning),
            "timezone": tz_name,
            "prompt": prompt_for("morning excavation"),
        })
    for hhmm, key in zip(daytime, DAYTIME_KEYS):
        entries.append({
            "name": f"get-what-you-want-{key}",
            "kind": "daytime_interrupt",
            "question_key": key,
            "trigger": "cron",
            "time": hhmm,
            "cron": cron_expr(hhmm),
            "timezone": tz_name,
            "prompt": prompt_for("daytime interrupt", hhmm, key),
        })
    entries.append({
        "name": "get-what-you-want-night-before",
        "kind": "night_before",
        "trigger": "cron",
        "time": night_before,
        "cron": cron_expr(night_before),
        "timezone": tz_name,
        "prompt": prompt_for("night-before plan"),
    })
    entries.append({
        "name": "get-what-you-want-evening-synthesis",
        "kind": "evening_synthesis",
        "trigger": "after_daytime_2100",
        "time": evening_after,
        "cron": None,
        "timezone": tz_name,
        "prompt": prompt_for("evening synthesis"),
    })

    crontab_lines = [f"CRON_TZ={tz_name}",
                     "# Get What You Want nudges (generated spec; review before installing)"]
    for e in entries:
        if e["cron"]:
            crontab_lines.append(
                f"{e['cron']} GET_WHAT_YOU_WANT_ANSWERS_DIR={answers_dir} "
                f"{python} {runner} --date $(TZ={tz_name} date +%F) --nudge "
                f"# {e['name']}")

    spec = {
        "bundle_version": config.get("bundle_version", "2.4.0"),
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
        "Muse: create one scheduled job per entry with trigger=cron, using "
        "its name, cron expression, timezone, and prompt verbatim. "
        "first_chat_of_day and after_daytime_2100 entries are behavior rules "
        "for the agent, not cron jobs; record them in the skill/heartbeat "
        "instructions instead.",
        "Plain crontab alternative: review spec.crontab_block, then add it "
        "with `crontab -e` yourself. Note a bare crontab nudge only prints "
        "the question to stdout; it does not message the person. The Muse "
        "scheduled-job route is the one that actually asks.",
        "Safe to re-run: generating the spec is idempotent. Before creating "
        "entries, check for existing jobs with the same names and update "
        "them instead of duplicating.",
        f"Verify after applying: list the created jobs, confirm "
        f"{sum(1 for e in entries if e['cron'])} cron entries in {tz_name}, "
        f"and run `{python} {runner} --date <today> --next` once by hand.",
    ]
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
