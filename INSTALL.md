# Install Get What You Want (for another Muse)

> **What this is:** a portable daily identity flow — morning excavation (13), daytime interrupts (6), night-before plan (4), evening synthesis (7); 30 exact questions, one at a time, answers logged verbatim. Bundle v2.4.0, questions v2.0.0.
> **Why it exists:** LLM turns are stateless and context dilutes, so agents improvise questions and lose position. State lives in files: `questions.json` (wording/order SSOT), a fail-closed stdlib runner, an append-only answers file.
> **Attribution (keep everywhere):** adapted from Dan Koe, "How to fix your entire life in 1 day" (https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1 · https://x.com/thedankoe/status/2010751592346030461), via Ariana Pineda's Instagram breakdown (https://www.instagram.com/share/BAgcXOvWs7). Wording is an adaptation, not Dan Koe verbatim.

## 1. Place the bundle and verify it

Copy this whole folder to `~/workspace/custom-skills/get-what-you-want-flow/` (or your skill folder of choice), keeping `scripts/`. Then verify the SSOT files before trusting them:

```bash
cd ~/workspace/custom-skills/get-what-you-want-flow
sha256sum SKILL.md questions.json flow_runner.py skill.yaml
# SKILL.md       ae5453e5200b21eab54bd677065d4048b241a99290e8c6528d96aacffc3d3518
# questions.json 0af27f0f6d77221c67232f2c246ad1782a447af72cf3b347e91451c3a933f7d0
# flow_runner.py 6c538f1b32bdc399525a011d0a21ed5647483f523fc9f9a589f52a7855d076cf
# skill.yaml     d8bdc8e279726b3dd489605499d115b4baac08e5601ff2f35e116bb7c422823a
python3 scripts/mirror_setup.py --check-only   # verifies setup.html embeds the three SSOT files byte-exact; prints "ok": true
```

Any hash mismatch: stop, re-copy from the source bundle, never hand-edit an SSOT file to make it match. `setup.html` alone is the shareable empty system; it embeds only the three SSOT files, so share the folder when the recipient also needs the scheduler/mirror scripts. To build the Space itself, follow `BUILD-YOUR-SPACE.md` — it describes the parts not shipped as code (app UI, host images) completely enough for your Muse to rebuild them, with a paste-ready prompt and verification checklist.

## 2. Configure for your person

```bash
cp config.example.json config.json
```

Edit **every** value in `config.json`: `person.name`, `person.host`, `timezone`, `schedule` (six daytime check-ins, night-before, evening-synthesis-after), `paths.skill_dir`, `paths.answers_dir`, `space.slug`. The example values are Oliver's (America/New_York; 11:00/13:30/15:15/17:00/19:30/21:00; night-before 20:45; host Milo; slug `fix-your-life-in-1-day`) — replace them. Known limit: `flow_runner.py`/`questions.json` do not read config yet; ET and the scheduled times are hardcoded there, and the answers dir defaults to `~/workspace/daily-questions` (override with `GET_WHAT_YOU_WANT_ANSWERS_DIR`). Keep config aligned with those until the runner is parameterized; `install_scheduler.py` warns when they diverge.

## 3. Smoke-test the runner (writes nothing to real answers)

```bash
GET_WHAT_YOU_WANT_ANSWERS_DIR=$(mktemp -d) python3 flow_runner.py --date $(TZ=America/New_York date +%F) --next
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

After any change to `SKILL.md`, `questions.json`, or `flow_runner.py`, run `python3 scripts/mirror_setup.py` to regenerate `setup.html` and re-verify byte-exact before sharing.

**Next step:** finish step 2, run the step 3 smoke test, and ask M01 exactly as printed.
