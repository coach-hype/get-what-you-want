---
name: get-what-you-want-flow
description: "Canonical Get What You Want daily identity flow for Oliver: morning excavation, daytime interrupts, night-before plan, evening synthesis. Use when logging or asking any Get What You Want question, checking position, slot-filling partial answers, nudging, skipping, or re-mirroring setup.html/Space. Holds exact wording, keys, order, and attribution; fail-closed stdlib runner; never invents questions or times."
---

# Get What You Want flow

> **What this is:** the canonical skill for Oliver's daily identity system — morning excavation (13), daytime interrupts (6), night-before plan (4), evening synthesis (7). One folder, one canonical question registry (ssot/registry.json), one configuration (config.json / ssot/config.example.json), one runner.
> **Why it exists:** LLM turns are stateless, conversation has no session state machine, and context dilutes. Shorthand topic lists made the agent improvise a question on Dec 24, 2026, and verbatim logging lagged behind a mode switch. State now lives outside the model, in files.
> **Benefits:** exact question wording and order come from one registry, answers stay verbatim and append-only, and any fresh agent resumes the flow from saved state alone.
> **How to use it:** run `flow_runner.py --date <today in configured timezone> --next`, ask only the exact question it prints, log the verbatim answer with `--log` (multi-part questions: `--partial` per slot first, see Slot filling); Space sync and setup re-mirror are optional follow-ups, never required to log; confirm logged with the next question named.
> **One next step:** `python3 ~/workspace/custom-skills/get-what-you-want-flow/flow_runner.py --date "$(TZ=<configured timezone> date +%F)" --status`

## Attribution — read this first, keep it everywhere
This repository was inspired by **Dan Koe's** framework via **Ariana Pineda's** breakdown. Adapted from **Dan Koe**, "How to fix your entire life in 1 day" — letter version https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1 , X version https://x.com/thedankoe/status/2010751592346030461 — via **Ariana Pineda's** Instagram breakdown, https://www.instagram.com/share/BAgcXOvWs7 (Oliver sent it Dec 14, 2026. the morning work is in Dan Koe's article, not her video). Question wording in `ssot/registry.json` (`questions.json` compatibility symlink) is our adaptation, not Dan Koe verbatim. The Space, any download, and any shared/portable copy must carry this attribution. Background synthesis lives in `ssot/registry.json` `_about` and this skill.

## The mechanism (why this prevents drift)
- **Single source of truth:** `ssot/registry.json` in this folder — every question, exact full-sentence wording, canonical order, ids, keys, and slots (30 questions, 27 slots across 12 questions, derived by `registry.py`). `questions.json` is a compatibility symlink to it. Schedule times and timezone live in configuration (`config.json`, else `ssot/config.example.json`, or `GET_WHAT_YOU_WANT_CONFIG`) and are not embedded in question content. Change question wording/slots HERE only, then re-mirror (Space + downloads); change times/timezone in config only. Nowhere else restates the questions.
- **External state, not memory:** position is derived from the append-only answers file `~/workspace/daily-questions/answers-YYYY-MM-DD.md` (created on first log; override dir with `GET_WHAT_YOU_WANT_ANSWERS_DIR`). A fresh/amnesiac agent runs `--status` and knows exactly where the day stands in one read.
- **Fail-closed runner:** `flow_runner.py` refuses out-of-order, duplicate, unknown-key, and empty logging, and its error says what failed, why, and the one fix. It prints a receipt (file + answer SHA-256, next question) after every log.
- **Turn envelope + dialogue state (COA-1408):** every JSON output from `flow_runner.py` keeps its existing fields and adds `dialogue_state` plus a `turn_envelope` carrying `acknowledgement`, `progress`, and exactly one `next_action` (`ask`, `log`, `phase_complete`, or `complete`). The composer builds question actions from `ssot/registry.json` and rejects any wording that is not byte-for-byte the canonical question. Verify with `bash scripts/check-dialogue-envelope.sh`; details in `docs/dialogue-turn-envelope.md`.
- **Durable reply obligations + reconciliation (COA-1409):** every accepted runner input/commit and refusal records a durable receipt, obligation, and outbox entry under `.reply-obligations/` beside the answers file. The delivery gate accepts only four reply endings — `prompt` (exact question), `confirmation`, `refusal` with exactly one `Fix:`, or `explicit_close` — and creates one idempotent delivery effect. If a process dies after committing an answer, or a commit hook fires twice, `python3 reply_obligations.py --answers-dir <dir> reconcile` rebuilds the owed turn from receipts/answers-file commit blocks and delivers it exactly once in effect without rewriting answers; a failing primary sink falls back to a durable fallback copy. Verify with `bash scripts/check-reply-obligations.sh`; details in `docs/reply-obligations.md`.
- **Voice endpointing + barge-in (COA-1410):** `voice_adapter.py` speaks only validated `turn_envelope` prompts via its exact question/message text, computes each turn's silence wait from the SSOT `endpointing` rules by turn type, capacity mode, and dysfluency (a host may only lengthen it), cancels playback and in-flight generation on speech onset with unique generation/epoch tokens, requeues the interrupted prompt only for sub-threshold noise, ignores stale `playback_finished` and late generation callbacks, and keeps liveness explicitly `alive: true` / `status: degraded` with a named warning when the adapter route is disabled. It never mutates or writes core dialogue state or answers files. Verify with `python3 voice_adapter.py --check` and `bash scripts/check-voice-adapter.sh`; details in `docs/voice-adapter.md`.
- **Playback confirmation + fallback (COA-1411):** `playback_confirmation.py` counts a reply as satisfied only with proof the person received it. Outbox `delivered` is a handoff, not proof. Voice hosts drive turns through `TurnDelivery` and call `resume()` when an interruption brings no new turn. Text hosts run `owed`, send that exact text, then run `confirm` with the channel's message id. Never confirm a send that returned no id. Details in `docs/playback-confirmation.md`.
- **Repair, overflow, amendments (COA-1413):** `repair_amend.py` holds stacked overflow verbatim without writing answers or moving position, applies a capture only to the current exact question after `--confirm`, and appends amendment records for corrections. A change to a logged answer goes through `repair_amend.py amend` or `repair_amend.py reopen`; never edit the answers file. Amendments never rewrite history or change position; `effective` replays original plus amendments into one effective answer with `original_sha256` and `effective_sha256`. Invalid amendments refuse with one fix and write nothing. Details in `docs/repair-amend.md`.
- **Meta/control router + design pause (COA-1414):** `meta_router.py` routes each utterance through the allowlist `answer`/`meta`/`control`/`design_talk` before logging. Meta talk is annotated and retained verbatim without filling a slot; routing leaves the current question and its slots unchanged; position stays unchanged unless an explicit control command is executed with `--execute` (skip calls the runner for the current exact question; pause/resume update router state). Design talk pauses the flow, fires no prompt command, and never authorizes a build. Low-confidence classifier labels ask one clarifying question. Details in `docs/meta-control.md`.
- **Reopen + effective mirror (COA-1415):** `repair_amend.py reopen --key KEY --reason TEXT --actor NAME` appends a reopen record so a closed question is open again at its place; `flow_runner.py --next` asks it again until re-logged. A whole-answer amendment that would drop a required slot below minimum refuses until reopened, then stays open and names the missing part. `space_mirror.py` mirrors the effective answer replay and its `effective_answer_state_sha256` matches `repair_amend.py effective`; the mirror stays non-authoritative and read-only. Details in `docs/reopen-mirror.md`.
- **Cold-boot proof + final metrics (COA-1416):** `scripts/cold_boot_conformance.py --bundle-only` runs the whole scenario from a temporary empty bundle and temporary answers/config only (exact wording, verbatim answers, early refusal, swallowed-prompt recovery, meta/design pause, amendment + mirror effective hash, completion, Space drift 0, byte-exact setup regeneration). `scripts/final_metrics.py` writes the synthetic final report (dead air 0, position violations 0) to `docs/final-metrics-report.json`. Verify with `bash scripts/check-cold-boot.sh`; details in `docs/cold-boot-and-metrics.md`.
- **Watchdogs (COA-1412):** `watchdog.py` asks the same question again when it did not arrive (delivery) or got no answer (response), then pauses or escalates after a set number of retries. Voice hosts drive `Watchdog` and call `tick()` every few seconds. Text hosts run `tick` on a schedule, send each text in `send`, and confirm it. Pass on every `notice` word for word, then run `confirm-notice` with the channel's message id. When the person says pause or resume, run `pause` or `resume`. Watchdogs never log, skip, or advance. Details in `docs/watchdogs.md`.
- **Commitment ledger (COA-1421):** every accepted `--log` files its commitments once into one ledger (`commitment_ledger.py`), with provenance to the check-in and one lane each. After each logged answer run `commitment_ledger.py candidates`, ask each `ask` line, and record the reply with `assent`. Details in `docs/commitment-ledger.md`.
- **Slot filling (registry v1.0.0 / questions v2.0.0):** multi-part questions carry required `slots` (name, label, min, max) in `ssot/registry.json` — M02, M03, M05, M06, M07, M08, M09, M11, M13, D2100, NB2 (1–3), EVE7 (2–3); `python3 registry.py` derives and prints the counts without hardcoding them. A slot is one required part, e.g. M02 = 3 `complaints` + 1 `unchanged`. Partial fragments are appended verbatim with `--partial <key> --slot <name> --actual-et HH:MM --answer-file <file>` under `#### partial` headers in the same answers file, the question stays open across turns/calls/compaction, and `--next`/`--status` print exactly what remains ("need 2 more complaints + 1 more unchanged"). `--log` refuses until every slot reaches its minimum, then logs the complete answer once (assembled verbatim from fragments, or `--answer-file` if given) with the hash receipt. Never log a partial as complete, never split or paraphrase a fragment to fill a slot — if one spoken answer covers several parts, file each part verbatim under its slot.
- **One question at a time, exact wording.** Never shorthand, never invent times or order, never summarize an answer. Answers are verbatim, meandering included, with the configured schedule label and a timezone-aware ISO-8601 actual timestamp plus configured IANA zone (for example `actual 2026-12-26T07:50:00-05:00 America/New_York`). Legacy answer files carrying old fixed-zone `HH:MM` headers still parse unchanged (dual-read).
- **Daytime interrupts may be logged even if a morning question is partial** (interleaving allowed; position still derives from the answers file).
- **Portable / LLM-agnostic:** plain JSON + Python 3 runner + this markdown. One dependency, Pydantic: `pip install -r requirements.txt`. Copy the folder to any LLM. set `GET_WHAT_YOU_WANT_ANSWERS_DIR` if answers live elsewhere. `setup.html` in this folder is the self-contained, shareable setup page (no external assets).

## The flow (times from config in the configured timezone, never invent)
- **Morning excavation, first thing** when Oliver is up, before other agenda: M01–M13 in order (pain → anti-vision → vision). `--phase morning_excavation`.
- **Daytime interrupts:** the configured check-in times (six questions: avoiding, filmed, toward, pretending, identity, alive/dead). `--phase daytime`.
- **Night-before:** NB1–NB4 at the configured night-before time. `plan_date = tomorrow` in the configured timezone. lock rest/sleep/meals/Bob walks before peak work. `--phase night_before`.
- **Evening synthesis:** EVE1–EVE7 after the configured evening-synthesis anchor. `--phase evening_synthesis`.
- Design conversations are not the flow: if Oliver is troubleshooting/designing the process, say so and do not fire questions or build work until he says go. Approval = execution. a question about design is not approval to build.

## Logging every answer (one leg — file is the sole source of truth)
1. **File:** `flow_runner.py --date YYYY-MM-DD --log <key> [--actual-at TIMESTAMP] [--answer-file <verbatim file>] [--late]` → receipt with hashes. `--actual-at` accepts `HH:MM` or an ISO-8601 timestamp and defaults to now in the configured timezone; `--actual-et HH:MM` remains accepted as a compatibility alias. New headers write the timezone-aware ISO timestamp plus configured IANA zone; old files with `HH:MM` fixed-zone headers still read unchanged. Slot questions first: one `--partial <key> --slot <name> [--actual-at TIMESTAMP] --answer-file <verbatim fragment> [--late]` per part until `--next` says all slots full, then `--log <key>` (answer-file optional, fragments assemble verbatim). A partial is not a logged answer — nothing is logged until `--log` succeeds, then the file write plus hash receipt is the complete log.
   - **Missed slot/question:** `--skip <key>` marks the current question skipped (position advances); backfill later with `--late` on `--partial`/`--log` (appended with `late: true`).
   - **Nudge:** `flow_runner.py --date YYYY-MM-DD --nudge` prints the current question once per day (deduped via a `#### nudge` marker in the answers file).
2. **Space mirror (optional, may lag):** save to Space `fix-your-life-in-1-day` via its `saveanswer` action (entryDate, section, questionKey, answer) where a matching key exists. Verify by readback when attempted. A lagging or failed Space save never blocks logging and never advances position; the answers file remains the sole source of truth. Space re-mirror is a separate follow-up.
No Dropbox `state_patch` is written by this flow; position derives from the answers file. (The state patch ledger is not part of logging.)
Then confirm logged, naming the question and the next one. If the file leg fails, say why and the one fix — never claim logged on a mirror or receipt alone.

## Surfaces that must stay aligned with this skill
- **Space `fix-your-life-in-1-day`** ("what you want."): explains this skill/flow, carries Dan Koe + Ariana Pineda attribution, shows today's position from saved answers, and offers the self-contained `setup.html` download. Presentation changes never change questions, counting, verbatim answers, or actions.
- **Old skill `become-who-you-want-checkins`:** pointer only. this skill is canonical (supersedes Dec 15, 2026 canonical note there).
- **AGENTS.md:** one pointer line only. **Dropbox copy:** generated mirror, never edited separately.
- Calendar check-in events carry a clickable link to the Space/chat (Oliver, Dec 20, 2026).

## Privacy
Answers are private. Public sharing only as a static snapshot with fresh approval each publish. never publish private answers. The shareable artifact is the empty system (`setup.html` + this folder), never Oliver's answers. Boundary: `template/` (questions, runner, skill, README) is shareable; `data/` (answers, state) is local-only and never shipped. `setup.html` embedded copies must be re-mirrored after any runner/question change.

## Pitfalls (failures that already cost a run)
- Shorthand topic list instead of exact strings → invented question (Dec 24, 2026). Fix: `--next` output or nothing.
- Conversational drift after an answer → position lost. Fix: log first, reflect second, next question from runner.
- Logging lag / mode switch → user waits. Fix: verbatim file ready before asking. one command logs and receipts.
- Design talk treated as build approval → work fired undesigned. Fix: design questions, show plan, wait for go.
- Key mismatch across surfaces (`complaints` vs Space `pain_complaints`) → sync fails. Fix: keys in ssot/registry.json match Space schema exactly. validate before claiming aligned.
- Claiming logged without the file write plus hash receipt → answer not actually recorded. Fix: require the runner receipt; mirrors may lag and never count as the log.
- Partial multi-part answer treated as complete ("Lack of money." = 1 of 3 complaints, Dec 24, 2026) → question closed early. Fix: slots in ssot/registry.json, `--partial` per part, `--log` fails closed until full.

## Graceful failures (if/then — never silent)

Every refusal is exit 1 with one `REFUSED: ... Fix: ...` line. Agent reads the Fix and acts; never edits history to "make it work".

- If answers file missing → `--status` shows next M01. Not an error; start with `--next`.
- If answers file unreadable/unwritable → runner names the path and says fix `GET_WHAT_YOU_WANT_ANSWERS_DIR` permissions. Do not switch to a different file.
- If `ssot/registry.json`/config missing or corrupt (or timezone/schedule invalid) → runner exits naming the file and error. Restore from template; never ask from memory.
- If key unknown → run `--status`, use `next_key`. Never guess a key.
- If out of order → log the current `next_key` first. If the skipped question was genuinely missed, `--late` backfills it; `--late` on a future question is refused.
- If date invalid (shape or calendar) or `--actual-et` not HH:MM → refused before any write. Re-run with `YYYY-MM-DD` / `HH:MM`.
- If two mode flags passed together → refused. Run one command.
- If `--slot` without `--partial`, or `--partial` lacks `--slot`/`--answer-file` → refused with the exact command shape.
- If `--answer-file` missing/not a file/unreadable → refused naming the path; write the verbatim answer file first, then log.
- If answer or fragment empty → refused. Never log an empty or paraphrased placeholder.
- If slot question incomplete → `--log` refused naming `remaining_text`; ask exactly those parts with `--partial`, never log partial as complete.
- If slot already at max or slot unknown → refused listing valid slots; fill a remaining slot or `--log`.
- If missed question → `--nudge` prints the exact current question once per day; if still missed, `--skip <key>` advances, then backfill later with `--late` (late only works for earlier/skipped questions).
- If `--skip` on a question with partial fragments → skip succeeds but returns a warning that partials are orphaned; backfill with `--late` or ignore.
- If answers file has malformed/unknown/duplicate headers or unknown slot partials → `--status`/log output includes `warnings`; report them, do not rewrite the file, fix only by appending a valid `--late` or manual correction named in the warning.
- If `--nudge` already sent for the current question → returns `already_sent`, no duplicate marker. If day complete → returns `day complete`.
- If duplicate `--log`/`--skip` → refused. Never append a second complete answer for the same key. A change to a logged answer goes through `repair_amend.py amend` or `repair_amend.py reopen`; never edit the answers file.
- If the Space mirror fails → it may lag; the answers file remains the source of truth; retry readback is optional and never blocks logging.
- If setup.html embedded copies are stale after a runner/SKILL change → re-mirror and verify byte-exact before sharing; never share stale copies.
- If a commit was accepted but the reply was interrupted (kill-after-commit) or a commit hook fired twice → run `python3 reply_obligations.py --answers-dir <answers dir> reconcile`; it rebuilds the owed turn from receipts/answers-file commit blocks and delivers exactly once in effect without rewriting answers. Never roll back or re-append the answer to force a reply.

## Scheduler (dry-run spec, then create jobs from it)
One command, safe to run twice, installs nothing by itself:
```
python3 ~/workspace/custom-skills/get-what-you-want-flow/scripts/install_scheduler.py
```
It reads `config.json` (else `ssot/config.example.json`), validates schedule times and timezone against the registry's question counts, and prints a spec: one cron entry per registry daytime question plus night-before, timezone from config, plus morning first-chat and evening entries, each with a full prompt. `installed` is always `false`; the operating agent creates the scheduled jobs from the spec (see `INSTALL.md`). Nudge prints the current question once per day (deduped in the answers file). Missed question: nudge once, then `--skip <key>` to move on, backfill later with `--late`.

## Scripts (one command each)
- `scripts/install_scheduler.py` — dry-run scheduler spec from config; `--write-spec PATH` is the only write; never silently installs.
- `scripts/mirror_setup.py` — regenerate `setup.html` embedded copies from the canonical SSOT files (SKILL.md, the `ssot/` data and code, requirements.txt, registry.py, flow_runner.py, dialogue_state.py, reply_obligations.py, voice_adapter.py, playback_confirmation.py, watchdog.py, repair_amend.py, meta_router.py) with a version + SHA-256 manifest, verify byte-exact; `--check-only` verifies without writing.
- `scripts/check-voice-adapter.sh` — full COA-1410 acceptance verification (barge-in matrix zero stale plays + resume, liveness when route disabled, voice adapter tests).
- `scripts/check-playback-confirmation.sh` — full COA-1411 acceptance verification (no turn satisfied without proof, owed turn kept after a cancel).
- `scripts/check-watchdogs.sh` — full COA-1412 acceptance verification (silent, speaking, paused, and unavailable-channel cases; no answer state written).
- `scripts/check-repair-amend.sh` — full COA-1413 acceptance verification (incomplete, stacked, late, and amendment scenarios preserve original bytes and position).
- `scripts/check-meta-router.sh` — full COA-1414 acceptance verification (position unchanged across status/skip/pause/change/design talk; meta retained without filling slots).
- `scripts/check-reopen-mirror.sh` — full COA-1415 acceptance verification (reopen refusal/success, slot-drop guard, mirror effective hash, end-to-end integration).
- `scripts/check-cold-boot.sh` — full COA-1416 acceptance verification (fresh-agent cold boot from temporary bundle, Space drift gate, byte-exact setup regeneration, zero-dead-air final metrics).
  Run after any change to those files and before sharing.

## Product bundle (v2.4.0)
This folder is the canonical bundle and single source of truth: `SKILL.md`, `ssot/registry.json` (with `questions.json` as a compatibility symlink), `flow_runner.py`, `registry.py`, `skill.yaml`, `ssot/config.example.json` (`config.json` local override), `scripts/`, `setup.html`, `INSTALL.md`, `SPACE-SPEC.md` (ADHD design rules, tech-stuff tab, first-viewport and pink contracts, Patterns/stats, word-cloud requirements), `DATA-CONTRACT.md` (answers table, list/save/delete actions, canonical keys), and `space-src/` (wordCloud.ts, analysis.ts, data.ts, theme.css source). Another Muse builds the whole system from `INSTALL.md` + `SPACE-SPEC.md`. Config drives the runner timezone/schedule and scheduler spec; question content lives only in the registry.

## Available connectors

- Space `fix-your-life-in-1-day` actions saveanswer and listanswers hold the dashboard copy of answers.
- Dropbox may hold an optional state patch ledger at `/Muse/00_RECORDS.cloud.jsonl`; it is not part of logging and is never required.
- No connector is needed to ask or log. The runner and answers file work offline.

## Alternatives for better results

- Improve this skill instead of adding a near-duplicate. The old become-who-you-want-checkins skill is pointer only.
- Share the empty system through setup.html. Never share private answers.
