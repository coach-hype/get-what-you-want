# Install Get What You Want (for another Muse)

> **What this is:** a portable daily identity flow — morning excavation (13), daytime interrupts (6), night-before plan (4), evening synthesis (7); 30 exact questions, one at a time, answers logged verbatim. Bundle v2.4.0, questions v2.0.0.
> **Why it exists:** LLM turns are stateless and context dilutes, so agents improvise questions and lose position. State lives in files: `registry.json` (canonical wording/order/slots; `questions.json` compatibility symlink), configuration (`config.json` / `config.example.json` for timezone and schedule), a fail-closed stdlib runner, an append-only answers file.
> **Attribution (keep everywhere):** this repository was inspired by Dan Koe's framework via Ariana Pineda's Instagram breakdown; adapted from Dan Koe, "How to fix your entire life in 1 day" (https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1 · https://x.com/thedankoe/status/2010751592346030461), via Ariana Pineda's Instagram breakdown (https://www.instagram.com/share/BAgcXOvWs7). Wording is an adaptation, not Dan Koe verbatim.

## 1. Place the bundle and verify it

Copy this whole folder to `~/workspace/custom-skills/get-what-you-want-flow/` (or your skill folder of choice), keeping `scripts/`. Then verify the SSOT files before trusting them:

```bash
cd ~/workspace/custom-skills/get-what-you-want-flow
sha256sum SKILL.md registry.json config.example.json registry.py flow_runner.py dialogue_state.py reply_obligations.py voice_adapter.py playback_confirmation.py watchdog.py repair_amend.py meta_router.py skill.yaml
# SKILL.md             f47d14c492eb05d99168e12a55bf5e7c93d0c4563786c425fe4bd65879ddaaa5
# registry.json        bca5e987dc12356676535fa626b5ea4c3329903db6091199ea2e2bc24ecba4bc
# config.example.json  6145dc12f7e0b6f6d9310aa4427ffc0d673664276dfb6041ec15c886d7170395
# registry.py          a479b2a75873b67fbe0d7534c6cc70aa8b627651775c4ebdb642b889243b3da5
# flow_runner.py       5fbf2614818186affe33e31e61dd4e531f85afca14c6cdea6c25d52c8d2c9b7e
# dialogue_state.py    09b3eac8dabe403a9ca4aa69f08fa8d559c957d0d4c6ae47280804df4898743c
# reply_obligations.py c141f516c53f1820683bfc829de00f6552864ce43a3f2feecaf9a10477394003
# voice_adapter.py     01346768a66ffdcf998aad89509086eb75a57e17de152013f8cc2b2e6301e400
# playback_confirmation.py f3c458bd7715dfe66ac2803526b46268fa9b1c33815c0b7969299b34acd9dc24
# watchdog.py          8edbbfd98a4f2bbc72de2c27754515a0f3e6386fdb4154a72d0d6de0addbe941
# repair_amend.py      8882b7f809cbd1daebb78cc4212e7493dc693240cf68344bae79a6f5188fcb9a
# meta_router.py       ab6e605b3191b24e3f71bee73b3281297038dbbce28805f57073ad3f48d72d84
# skill.yaml           d8bdc8e279726b3dd489605499d115b4baac08e5601ff2f35e116bb7c422823a
python3 registry.py                            # derives question/slot counts from registry.json and verifies approved totals
python3 scripts/mirror_setup.py --check-only   # verifies setup.html embeds the canonical SSOT files byte-exact; prints "ok": true
```

Any hash mismatch: stop, re-copy from the source bundle, never hand-edit an SSOT file to make it match. `setup.html` alone is the shareable empty system; it embeds the canonical SSOT files, so share the folder when the recipient also needs the scheduler/mirror scripts. To build the Space itself, follow `BUILD-YOUR-SPACE.md` — it describes the parts not shipped as code (app UI, host images) completely enough for your Muse to rebuild them, with a paste-ready prompt and verification checklist.

## 2. Configure for your person

```bash
cp config.example.json config.json
```

Edit **every** value in `config.json`: `person.name`, `person.host`, `timezone` (IANA name), `timezone_label` (short display label), `schedule` (one daytime check-in per daytime question, night-before, evening-synthesis-after), `paths.skill_dir`, `paths.answers_dir`, `space.slug`. The example values are Oliver's (America/New_York; 11:00/13:30/15:15/17:00/19:30/21:00; night-before 20:45; host Milo; slug `fix-your-life-in-1-day`) — replace them. `flow_runner.py` and the scripts read config.json when present (else config.example.json, or `GET_WHAT_YOU_WANT_CONFIG`), so changing timezone/schedule retimes the runner and generated schedule; answer headers carry timezone-aware ISO timestamps plus the configured IANA zone. Schedule content is not stored in `registry.json` or `questions.json`; question/slot counts are derived from `registry.json` by `registry.py`. `GET_WHAT_YOU_WANT_ANSWERS_DIR` still overrides `paths.answers_dir`. Legacy answer files with old fixed-zone `HH:MM` headers remain readable unchanged.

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

After any change to `SKILL.md`, `registry.json`, `config.example.json`, `registry.py`, `flow_runner.py`, `dialogue_state.py`, `reply_obligations.py`, `voice_adapter.py`, `playback_confirmation.py`, `watchdog.py`, `repair_amend.py`, or `meta_router.py`, run `python3 scripts/mirror_setup.py` to regenerate `setup.html` and re-verify byte-exact before sharing.

**Next step:** finish step 2, run the step 3 smoke test, and ask M01 exactly as printed.
