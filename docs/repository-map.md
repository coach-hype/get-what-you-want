# Map of the code

**What this is:** a list of each file and what it does.
**Why it exists:** the repository has many parts, and a visitor needs one place to find each one.
**Benefits:** you can go straight to the file or page you came for, without reading the whole codebase.
**How to use it:** find the name you want in the list below, then open that file.
**One next step:** read the line for `README.md` and follow its link back to the front page.

## Attribution

This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.

## Repository map

- `README.md` — this front page.
- `INSTALL.md` — step-by-step install and smoke test.
- `SKILL.md` — the canonical skill an agent reads.
- `ssot/` — the one home for every question and setting: data, Pydantic models, the only loader, and generated schemas. Start at `ssot/README.md`.
- `store.py` — the local database beside your answers files, so the assistant can search across days. See `docs/store.md`.
- `unschedule.py` — resettable seasons of rest and play first, open work voids, retroactive sprints with a break, and the day-off pause. See `docs/unschedule.md`.
- `commitment_ledger.py` — one ledger for every commitment from a check-in: files each item once with provenance, binds a lane, and closes only with a receipt. See `docs/commitment-ledger.md`.
- `micro_sequence.py` — one tiny step at a time from a stalled item or a stuck moment: one offer, a checked plan, one spoken step, and a full win for starting. See `docs/micro-sequence.md`.
- `task_types.py` — one kind of task tagged after a yes, silent drop records, one curious question at a morning or evening check-in, and a matched intervention offer. See `docs/task-types.md`.
- `playbook.py` — one low-dopamine state block at a time from the SSOT, with the crisis reply first and a banned-word check. See `docs/playbook-and-capacity.md`.
- `capacity.py` — the person's chosen capacity mode for the rest of the day, its step-down offers, and the return to the default mode on a new day. See `docs/playbook-and-capacity.md`.
- `intervention_log.py` — the validated help log written through `store.py`, with counts by state, intervention, slot, and outcome. See `docs/playbook-and-capacity.md`.
- `references/low-dopamine-playbook.md` — the owner's low-dopamine playbook, copied word for word, with an amnesiac header.
- `ssot/registry.json` — the canonical registry for question wording, order, keys, slots, and approved totals (`questions.json` is a compatibility symlink).
- `ssot/config.example.json` — canonical configuration for timezone, schedule, paths, and host; copy to local `config.json` to override.
- `registry.py` — canonical loader that validates registry/config, derives counts, and builds schedule labels.
- `flow_runner.py` — the fail-closed Python runner that holds position and logs timezone-aware answers verbatim, with dual-read support for legacy answer files.
- `dialogue_state.py` — read-only dialogue state snapshot and turn envelope composer (acknowledgement, progress, one exact-wording next action); compares emitted question strings byte-for-byte against `ssot/registry.json`.
- `conformance.py` — checks one day's answers file and reply receipts against the registry; a deliberate skip passes as `skipped`, and only a question with no logged answer and no skip fails.
- `reply_obligations.py` — durable reply obligations, outbox, idempotent reconciler, delivery gate, and fallback delivery guaranteeing every accepted input or commit ends in a prompt, confirmation, refusal with one fix, or explicit close.
- `voice_adapter.py` — deterministic voice endpointing, playback-finished handling, cancel/requeue, and barge-in generation guard; explicit liveness when the adapter route is disabled; never mutates core dialogue state.
- `playback_confirmation.py` — counts a reply as satisfied only with proof the person received it, by finished playback or a confirmed fallback send; keeps interrupted turns owed and brings them back.
- `watchdog.py` — asks again when a question does not arrive or gets no answer, within limits, then pauses or escalates with a plain message; never changes an answer or your place.
- `repair_amend.py` — append-only repair, overflow capture, and amendment records; preserves original bytes and position, replays one effective answer.
- `meta_router.py` — allowlisted meta/control router with design pause; meta talk is retained without filling slots, and position stays unchanged unless an explicit control command is executed.
- `space_mirror.py` — registry-derived Space mirror contract and read-only answer mirror planner (effective answer hash, zero key drift, never advances flow position).
- `setup.html` — self-contained shareable setup page with byte-exact embedded copies of the core files.
- `scripts/` — setup mirror, scheduler spec generator, worker isolation check, baseline acceptance check, and Space mirror acceptance check.
- `docs/aim-and-principles.md` — why the project exists and what its owner wants it to feel like, with his words.
- `docs/decisions.md` — every product decision and its reason, with the owner's words, and what was left out.
- `docs/research/` — the research behind each feature and the tagline test results. Start at `docs/research/README.md`.
- `docs/research/adhd-dry-run/` — seven simulated ADHD users play one full day: profiles, sources, turn logs and ranked sticking points.
- `docs/worker-isolation.md` — the worker isolation rule and how to verify it.
- `docs/space-mirror-contract.md` — the Space mirror contract, effective answer hash rule, and verification command.
- `docs/dialogue-turn-envelope.md` — the turn envelope schema, dialogue state fields, exact registry wording rule, and verification command.
- `docs/reply-obligations.md` — durable reply obligation state, commit receipt identity, reconciler recovery, delivery gate, fallback delivery, and verification command.
- `docs/voice-adapter.md` — voice endpointing, playback-finished handling, cancel/requeue, barge-in generation guards, explicit route-disabled liveness, and verification commands.
- `docs/playback-confirmation.md` — what counts as proof of receipt, channel fallback, resuming an owed turn, and known limits.
- `docs/watchdogs.md` — the two timers, what holds or restarts them, the operations journal, and known limits.
- `docs/repair-amend.md` — incomplete, stacked, late, and amendment paths, effective-answer replay, and known limits.
- `docs/meta-control.md` — allowlisted intents, design pause, meta retention, explicit control execution, and known limits.
- `docs/reopen-mirror.md` — reopen rules, slot-drop refusal, effective mirror hash, and known limits.
- `docs/cold-boot-and-metrics.md` — fresh-agent cold-boot proof, Space drift gate, byte-exact setup regeneration, and the final zero-dead-air metrics report (`docs/final-metrics-report.json`).
- `docs/playbook-and-capacity.md` — the playbook, capacity mode, help log, and skill installer commands.
- `docs/legacy-skill-notes.md` — the long detail from the earlier skill, kept for reference after the live skill became short.
- `scripts/install_skill.py` — copies `SKILL.md`, `skill.yaml`, and `references/` into each folder in `install.skill_dirs`, writes `BUNDLE_DIR`, and checks copies with `--check`.
- `scripts/check_skill_evals.py` — checks the eval file shape, duplicate prompts, and replays the sample session against real receipts.
- `evals/README.md` — how the skill evals work and how to run the prompt lists against a host model by hand.
- `evals/skill-evals.json` — eight trigger prompts, eight near-miss prompts, and a three-turn sample session.
- `baseline/` — synthetic dialogue fixtures, event fields, and reproducible turn/dead-air baseline metrics (COA-1405).
- `tests/` — synthetic-only baseline, registry/config, Space mirror, turn envelope, reply obligation, voice adapter, playback confirmation, watchdog, repair/amendment, meta/control, and reopen/mirror integration acceptance tests; scripts/ carries the cold-boot conformance proof and final metrics generator.
- `tests/test_skill.py` — tests that the live skill files fit the byte budget, the skill text holds the crisis protocol and states, the installer copies and checks folders, and the eval checker catches differences.
- `BUILD-YOUR-SPACE.md`, `SPACE-SPEC.md`, `DATA-CONTRACT.md`, `space-src/` — specification and source for building the companion Space UI.
- `skill.yaml` — skill metadata.
- `bin/run-all-tickets`, `runner/` — builds the open tickets one after another with an AI worker, checks and merges each one, then audits the result. Start at `runner/README.md`.
- `scripts/check-private.mjs` — the privacy gate: no personal paths, keys or emails in public files.
- `LICENSE` — the MIT license, generated from `templates/LICENSE.tmpl` and the SSOT.
- `CONTRIBUTING.md` — the steps to take before a pull request, and how to give feedback without code, generated from `templates/CONTRIBUTING.md.tmpl`.
- `.github/pull_request_template.md` — the pull request form with one checkbox and one receipt box for each step.
- `requirements-dev.txt` — the pinned SkillSpector version for contributors.
- `skills/dry-run/SKILL.md` — the read-only dry-run skill contributors run on their own model.
- `scripts/render_public.py` — writes the public pages from `templates/` and the SSOT, with a `--check` mode.
- `scripts/check_skill_safety.py` — scans every `SKILL.md` with the pinned SkillSpector version.
- `templates/` — templates for `LICENSE`, `CONTRIBUTING.md`, `README.md`, `docs/walkthroughs/` and `examples/`.
- `docs/walkthroughs/flourishing-engine.md` — one small real problem fixed with the Flourishing Engine.
- `docs/walkthroughs/the-antidote.md` — one small real problem fixed with The Antidote.
- `docs/walkthroughs/rel8r.md` — one small real problem fixed with Rel8r.
- `docs/walkthroughs/continuity-bible.md` — one small real problem fixed with the Continuity Bible.
- `examples/flourishing-engine-example.md`, `examples/the-antidote-example.md`, `examples/rel8r-example.md`, `examples/continuity-bible-example.md` — made-up filled-in examples paired with the walkthroughs.
- `docs/repository-map.md` — this map of the code.
- `tests/test_docs_amnesiac.py` — checks that every doc opens with the headings from the SSOT.
- `tests/test_public_pages.py` — checks the generated pages, contributor files and dry-run skill.

## Build status

This repository was seeded and published in **Phase R** (ticket **COA-1404**) under epic **COA-1403**.

Epic COA-1403 covers the Get What You Want system. Phase R (COA-1404) covers seeding this repository from the bundle, adding worker isolation, and publishing this README front page. COA-1405 adds the synthetic dialogue baseline fixtures, event fields, and turn/dead-air metric definitions under `baseline/`. COA-1406 adds the canonical registry and configuration promotion: schedule content moves out of question content into config, timestamps and timezone handling are config-driven with dual-read compatibility for old answer files, and counts derive from the registry. COA-1407 aligns the Space mirror with the registry: the registry-derived mirror contract has zero key drift, keeps read-only legacy aliases, hashes payloads with the effective answer hash, and never advances flow position. COA-1408 adds the dialogue turn envelope and composer: every runner outcome carries machine-readable dialogue state, an acknowledgement, progress, and one next action, while all existing output fields remain valid and every emitted question string is compared byte-for-byte against `ssot/registry.json`. COA-1409 adds durable reply obligations and reconciliation: every accepted input or commit is recorded as a receipt/obligation with an outbox delivery, guarded by a four-ending delivery gate and fallback delivery; kill-after-commit and duplicate-hook recovery rebuild owed turns from receipts and answers-file commit blocks exactly once in effect without rolling back answers. COA-1410 adds the voice endpointing and barge-in adapter: speech onset cancels playback and in-flight generation with epoch/generation guards, sub-threshold noise cancels and requeues with a fresh token, stale playback-finished and generation callbacks are ignored, route disable keeps liveness explicitly alive/degraded, and core dialogue state stays untouched. COA-1411 adds playback confirmation and channel fallback: a reply is satisfied only when playback finishes or the fallback channel returns a receipt for the exact text, and an owed turn survives cancels, interruptions, and restarts. COA-1412 adds delivery and response watchdogs: silence is followed by the same question again, within limits, and then by a clear pause or escalation message. COA-1413 adds repair, overflow capture, and append-only amendment records: incomplete and stacked input, late additions, and corrections preserve original bytes and position, and effective answers replay from original plus amendments. COA-1414 adds the meta and control router with design pause: an allowlist separates process talk from answers, meta talk is retained without filling slots, and design talk pauses the flow without building. COA-1415 integrates the reopen path, slot-drop amendment guard, effective-answer mirror hash, and end-to-end repair/meta/runner/mirror position integrity while keeping the mirror non-authoritative. COA-1416 proves cold-boot portability from a temporary bundle alone, gates zero Space key drift, regenerates setup byte-exact, and reports final synthetic metrics with zero dead air.
