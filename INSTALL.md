# Install Get What You Want (for another Muse)

> **What this is:** a portable daily identity flow — morning excavation (13), daytime interrupts (6), night-before plan (4), evening synthesis (7); 30 exact questions, one at a time, answers logged verbatim. Bundle v2.4.0, questions v2.0.0.
> **Why it exists:** LLM turns are stateless and context dilutes, so agents improvise questions and lose position. State lives in files: `ssot/registry.json` (canonical wording/order/slots; `questions.json` compatibility symlink), configuration (`config.json` / `ssot/config.example.json` for timezone and schedule), a fail-closed runner (Python 3 plus the pinned Pydantic in `requirements.txt`), an append-only answers file.
> **Attribution (keep everywhere):** this repository was inspired by Dan Koe's framework via Ariana Pineda's Instagram breakdown; adapted from Dan Koe, "How to fix your entire life in 1 day" (https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1 · https://x.com/thedankoe/status/2010751592346030461), via Ariana Pineda's Instagram breakdown (https://www.instagram.com/share/BAgcXOvWs7). Wording is an adaptation, not Dan Koe verbatim.

## 1. Place the bundle and verify it

Copy this whole folder to `~/workspace/custom-skills/get-what-you-want-flow/` (or your skill folder of choice), keeping `scripts/`. Then install the one dependency and verify the files before trusting them:

```bash
cd ~/workspace/custom-skills/get-what-you-want-flow
python3 -m venv .venv && . .venv/bin/activate   # a private Python for this folder
pip install -r requirements.txt                # the one dependency: Pydantic, pinned
python3 registry.py                            # derives question/slot counts from ssot/registry.json and verifies approved totals
python3 scripts/mirror_setup.py --check-only   # verifies setup.html embeds the canonical SSOT files byte-exact; prints "ok": true
```

`setup.html` carries the SHA-256 of every embedded file, so the last command is the hash check. Any mismatch: stop, re-copy from the source bundle, never hand-edit an SSOT file to make it match. `setup.html` alone is the shareable empty system; it embeds the canonical SSOT files, so share the folder when the recipient also needs the scheduler/mirror scripts. To build the Space itself, follow `BUILD-YOUR-SPACE.md` — it describes the parts not shipped as code (app UI, host images) completely enough for your Muse to rebuild them, with a paste-ready prompt and verification checklist.

## 2. Configure for your person

```bash
cp ssot/config.example.json config.json
```

Edit **every** value in `config.json`: `person.name`, `person.host`, `timezone` (IANA name), `timezone_label` (short display label), `schedule` (one daytime check-in per daytime question, night-before, evening-synthesis-after), `paths.skill_dir`, `paths.answers_dir`, `space.slug`. The example values are Oliver's (America/New_York; 11:00/13:30/15:15/17:00/19:30/21:00; night-before 20:45; host Milo; slug `fix-your-life-in-1-day`) — replace them. `flow_runner.py` and the scripts read config.json when present (else ssot/config.example.json, or `GET_WHAT_YOU_WANT_CONFIG`), so changing timezone/schedule retimes the runner and generated schedule; answer headers carry timezone-aware ISO timestamps plus the configured IANA zone. Schedule content is not stored in `ssot/registry.json` or `questions.json`; question/slot counts are derived from `ssot/registry.json` by `registry.py`. `GET_WHAT_YOU_WANT_ANSWERS_DIR` still overrides `paths.answers_dir`. Legacy answer files with old fixed-zone `HH:MM` headers remain readable unchanged.

## Install the skill

List your skill folders under `install.skill_dirs` in your own `config.json`. Then run the installer and check the copies:

```bash
python3 scripts/install_skill.py
python3 scripts/install_skill.py --check
```

The installer copies `SKILL.md`, `skill.yaml` and `references/` into each listed folder, writes a `BUNDLE_DIR` file with this bundle's path, creates a missing folder, and touches nothing else there. With an empty list it writes nothing and reports `no install folders are listed`. `--check` writes nothing and exits 1 with one `Fix:` naming each folder whose copy differs or is missing.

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

Then create the entries yourself from the spec: one Muse scheduled job per `trigger: "cron"` entry (six daytime interrupts + night-before), using its `name`, `cron`, `timezone`, and `prompt` verbatim. Morning excavation (`first_chat_of_day`) and evening synthesis (`after_daytime_2100`) are agent behavior rules, not cron jobs — put them in your skill/heartbeat instructions. Check for existing jobs with the same names first; update, never duplicate. Verify by listing the jobs and running `--next` once by hand. (A bare crontab block is included in the spec, but a crontab nudge only prints to stdout — it does not message the person. The Muse scheduled-job route is what actually asks.)

## 5. Run the flow (one leg)

Read `SKILL.md` in full; it is canonical for wording, slots, skips, and failures. The rules that must not drift: ask only the exact question `--next` prints, one at a time; log answers verbatim (`--partial` per slot for multi-part questions until all slots fill, then `--log`); the answers file plus the runner's hash receipt is the **sole source of truth**; a Space mirror is optional, may lag, and never blocks logging or advances position; no Dropbox `state_patch` is part of logging. Missed question: `--nudge` once, `--skip` to move on, `--late` to backfill. Answers are private — share only the empty system, never someone's answers.

After any change to `SKILL.md`, `requirements.txt`, a file in `ssot/`, or a runner module, run `python3 scripts/mirror_setup.py` to regenerate `setup.html` and re-verify byte-exact before sharing.

**Next step:** finish step 2, run the step 3 smoke test, and ask M01 exactly as printed.
