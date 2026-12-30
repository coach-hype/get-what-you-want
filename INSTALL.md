# Install Get What You Want

**What this is:** the steps to set up the daily check-ins with any assistant, or on your own computer.
**Why it exists:** a fresh reader, or a fresh assistant, needs each step written out.
**Benefits:** you go from an empty folder to a first question, and test runs never touch real answers.
**How to use it:** do the sections in order and run each command as written.
**One next step:** start with section 1 and check the files.

> **Attribution (keep everywhere):** this repository was inspired by Dan Koe's framework via Ariana Pineda's Instagram breakdown; adapted from Dan Koe, "How to fix your entire life in 1 day" (https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1 · https://x.com/thedankoe/status/2010751592346030461), via Ariana Pineda's Instagram breakdown (https://www.instagram.com/share/BAgcXOvWs7). Wording is an adaptation, not Dan Koe verbatim.

## 1. Run one setup command

Copy this whole folder to `~/get-what-you-want/` (or your assistant's skill folder), keeping `scripts/`. You need Python 3.11 or newer; `python3 --version` shows yours. Then run one command and verify the files before trusting them:

```bash
cd ~/get-what-you-want
python3 scripts/setup.py                            # makes .venv, installs requirements.txt, asks four questions, saves config.json, then runs doctor
python3 flow/registry.py                            # derives question/slot counts from ssot/registry.json and verifies approved totals
python3 scripts/mirror_setup.py --check-only   # verifies setup.html embeds the canonical SSOT files byte-exact; prints "ok": true
```

`scripts/setup.py` makes `.venv` (a private Python for this folder) and installs the two packages it needs (`requirements.txt`: Pydantic and RapidFuzz, at fixed versions). It then asks four questions one at a time: your name, your time zone, whether the check-in times suit you, and the folder for your answers. It saves `config.json` with only the six personal sections (`person`, `paths`, `schedule`, `space`, `timezone`, `timezone_label`); the loader fills in every other section. It runs `scripts/doctor.py` at the end. On Python older than 3.11, it says plainly that 3.11 is needed. If `config.json` already exists, it changes nothing and says so.

`setup.html` carries the SHA-256 of every embedded file, so the last command is the hash check. Any mismatch: stop, re-copy from the source bundle, never hand-edit an SSOT file to make it match. `setup.html` alone is the shareable empty system; it embeds the canonical SSOT files, so share the folder when the recipient also needs the scheduler/mirror scripts. For the space page, see section 6.

## 2. Configure for your person

Step 1 already saved `config.json` with your name, time zone, check-in times and answers folder. To change one, edit `config.json`: `person.name`, `person.host`, `timezone` (IANA name), `timezone_label` (short display label), `schedule` (one daytime check-in per daytime question, night-before, evening-synthesis-after), `paths.answers_dir`, `space.slug`. The example values are made up (America/New_York; 11:00/13:30/15:15/17:00/19:30/21:00; night-before 20:45; host your assistant; slug `fix-your-life-in-1-day`) — replace them. If the check-in times do not suit you, step 1 lets you type your own. The six daytime times are Dan Koe's own. `flow_runner.py` and the scripts read config.json when present (else ssot/config.example.json, or `GET_WHAT_YOU_WANT_CONFIG`), so changing timezone/schedule retimes the runner and generated schedule; answer headers carry timezone-aware ISO timestamps plus the configured IANA zone. Schedule content is not stored in `ssot/registry.json` or `questions.json`; question/slot counts are derived from `ssot/registry.json` by `flow/registry.py`. `GET_WHAT_YOU_WANT_ANSWERS_DIR` still overrides `paths.answers_dir`. Legacy answer files with old fixed-zone `HH:MM` headers remain readable unchanged.

## Install the skill

List your skill folders under `install.skill_dirs` in your own `config.json`. Then run the installer and check the links:

```bash
python3 scripts/install_skill.py
python3 scripts/install_skill.py --check
```

The installer links each listed folder to this one, so updating this folder updates the skill everywhere. An older copied folder is moved to `install.backup_dir` first, never deleted. It creates a missing link and changes nothing on a second run. Keep this folder where it is: if you move it, run the installer again. With an empty list it writes nothing and reports `no install folders are listed`. `--check` writes nothing and exits 1 with one `Fix:` naming each folder that is not a link to this one.

## 3. Smoke-test the runner (writes nothing to real answers)

```bash
GET_WHAT_YOU_WANT_ANSWERS_DIR=$(mktemp -d) python3 flow_runner.py --date "$(TZ=America/New_York date +%F)" --next  # use the configured timezone
# expect next_id "M01", next_key "pain_tolerate", and its exact question
```

## 4. Schedule it (dry-run first, no silent install)

```bash
python3 scripts/install_scheduler.py            # dry-run: prints installed:false + spec JSON + instructions; writes nothing
python3 scripts/install_scheduler.py --write-spec schedule-spec.json   # optional: save the spec
```

Then create the entries yourself from the spec: one scheduled job in your assistant per `trigger: "cron"` entry (six daytime interrupts + night-before), using its `name`, `cron`, `timezone`, and `prompt` verbatim. Morning excavation (`first_chat_of_day`) and evening synthesis (`after_daytime_2100`) are agent behavior rules, not cron jobs — put them in your skill/heartbeat instructions. Check for existing jobs with the same names first; update, never duplicate. The commands use this folder and its own `.venv` Python, so run this again if you move the folder. At the end of a day, `python3 flow_runner.py --date DATE --proof` shows which check-ins ran, arrived and were answered. Verify by listing the jobs and running `python3 flow_runner.py --due` once by hand. (A bare crontab block is included in the spec, but a crontab nudge only prints to stdout — it does not message the person. A scheduled job in your assistant is what actually asks.)

## 5. Run the flow (one leg)

Read `SKILL.md` in full; it is canonical for wording, slots, skips, and failures. The rules that must not drift: ask only the exact question `--due` or `--next` prints, one at a time; log answers verbatim (`--partial` per slot for multi-part questions until all slots fill, then `--log`); the answers file plus the runner's hash receipt is the **sole source of truth**; a Space mirror is optional, may lag, and never blocks logging or advances position; no Dropbox `state_patch` is part of logging. Missed question: `--skip` to move on, `--late` to backfill. Answers are private — share only the empty system, never someone's answers.

After any change to `SKILL.md`, `requirements.txt`, a file in `ssot/`, or a runner module, run `python3 scripts/mirror_setup.py` to regenerate `setup.html` and re-verify byte-exact before sharing.

## 6. Offer the space (asked once)

```bash
python3 space/sync.py offer
```

Say what `ask` prints, then save the reply: `python3 space/sync.py offer --answer yes` (or `no`, `later`). On yes, follow [hosts](hosts/README.md). Credits: [CREDITS.md](CREDITS.md).

## 7. Check the whole setup

```bash
python3 scripts/doctor.py
```

Each problem comes with one fix. Notes for your assistant are in [hosts](hosts/README.md).

**Next step:** run step 1 on your own computer, then the step 3 smoke test, and ask M01 exactly as printed.
