# Map of the code

**What this is:** a list of each file and what it does.
**Why it exists:** the repository has many parts, and a visitor needs one place to find each one.
**Benefits:** you can go straight to the file or page you came for, without reading the whole codebase.
**How to use it:** find the name you want in the list below, then open that file.
**One next step:** read the line for `README.md` and follow its link back to the front page.

## Attribution

<!-- fill {{part:credit-inspired}} -->
This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.
<!-- /fill -->

## Start here

- `README.md` — the front page, generated from `templates/README.md.tmpl`.
- `INSTALL.md` — step-by-step install and smoke test.
- `SKILL.md` — the canonical skill an agent reads.
- `flow_runner.py` — the fail-closed Python runner that holds position and logs timezone-aware answers verbatim, with dual-read support for legacy answer files.
- `examples/demo.py` — a short check-in with made-up answers, run for real.
- `examples/good-habits/` — six ideas from this project, one short file each. Copy them.
- `docs/README.md` — the list of every doc, written by `scripts/triadic.py`.

## One home for every value

- `ssot/` — the one home for every question and setting: data, Pydantic models, the only loader, and generated schemas. Start at `ssot/README.md`.
- `ssot/registry.json` — the canonical registry for question wording, order, keys, slots, and approved totals (`questions.json` is a compatibility symlink).
- `ssot/config.example.json` — canonical configuration for timezone, schedule, paths, and host; copy to local `config.json` to override.
- `flow/registry.py` — canonical loader that validates registry/config, derives counts, and builds schedule labels.

## One turn

- `flow/dialogue_state.py` — read-only dialogue state snapshot and turn envelope composer (acknowledgement, progress, one exact-wording next action); compares emitted question strings byte-for-byte against `ssot/registry.json`.
- `flow/reply_obligations.py` — durable reply obligations, outbox, idempotent reconciler, delivery gate, and fallback delivery guaranteeing every accepted input or commit ends in a prompt, confirmation, refusal with one fix, or explicit close.
- `flow/voice_adapter.py` — deterministic voice endpointing, playback-finished handling, cancel/requeue, and barge-in generation guard; explicit liveness when the adapter route is disabled; never mutates core dialogue state.
- `flow/playback_confirmation.py` — counts a reply as satisfied only with proof the person received it, by finished playback or a confirmed fallback send; keeps interrupted turns owed and brings them back.
- `flow/watchdog.py` — asks again when a question does not arrive or gets no answer, within limits, then pauses or escalates with a plain message; never changes an answer or your place.

## Changing course

- `flow/repair_amend.py` — append-only repair, overflow capture, and amendment records; preserves original bytes and position, replays one effective answer.
- `flow/meta_router.py` — allowlisted meta/control router for pause, resume, and design talk; meta talk is retained without filling slots, `pause` and `resume` always save their state, and position stays unchanged unless an explicit control command is executed.
- `flow/pause.py` — reads a user pause or design pause from the router's `router-DATE.json` file, so the runner holds the questions while paused; a missing or damaged file reads as not paused.

## Doing what you said

- `flow/commitment_ledger.py` — one ledger for every commitment from a check-in: files each item once with provenance, binds a lane, and closes only with a receipt. See `docs/3-reference/commitment-ledger.md`.
- `flow/micro_sequence.py` — one tiny step at a time from a stalled item or a stuck moment: one offer, a checked plan, one spoken step, and a full win for starting. See `docs/3-reference/micro-sequence.md`.
- `flow/task_types.py` — one kind of task tagged after a yes, silent drop records, one curious question at a morning or evening check-in, and a matched intervention offer. See `docs/3-reference/task-types.md`.
- `flow/checkin_proof.py` — whether each check-in ran, arrived and was answered. See `docs/3-reference/crisis-and-due.md`.
- `flow/clock.py` — the only place the program asks what time it is, so a test can play another day.
- `flow/crisis.py` — the check every answer passes through, and the hold that keeps the next question back. See `docs/3-reference/crisis-and-due.md`.
- `flow/due.py` — the question that fits the time of day. See `docs/3-reference/crisis-and-due.md`.
- `flow/playbook.py` — one low-dopamine state block at a time from the SSOT, with the crisis reply first and a banned-word check. See `docs/3-reference/playbook-and-capacity.md`.
- `flow/capacity.py` — the person's chosen capacity mode for the rest of the day, its step-down offers, and the return to the default mode on a new day. See `docs/3-reference/playbook-and-capacity.md`.
- `flow/intervention_log.py` — the validated help log written through `flow/store.py`, with counts by state, intervention, slot, and outcome. See `docs/3-reference/playbook-and-capacity.md`.
- `flow/unschedule.py` — resettable seasons of rest and play first, open work voids, retroactive sprints with a break, and the day-off pause. See `docs/3-reference/unschedule.md`.
- `references/low-dopamine-playbook.md` — the owner's low-dopamine playbook, copied word for word, with an amnesiac header.

## Keeping and checking

- `flow/store.py` — the local database beside your answers files, so the assistant can search across days. See `docs/3-reference/store.md`.
- `flow/private_files.py` — sets the answers folder to `0700`, and the program's own files and subfolders there to `0600` and `0700`, after each save; leaves other files and links alone.
- `flow/conformance.py` — checks one day's answers file and reply receipts against the registry; a deliberate skip passes as `skipped`, and only a question with no logged answer and no skip fails.
- `flow/space_mirror.py` — registry-derived Space mirror contract and read-only answer mirror planner (effective answer hash, zero key drift, never advances flow position).
- `setup.html` — self-contained shareable setup page with byte-exact embedded copies of the core files.
- `space-src/` — source for the optional Space page. Start at `docs/2-how-to/build-your-space.md`.

## Skills

- `skills/README.md` — the list of skills.
- `skills/template/SKILL.md` — a blank skill to copy.
- `skills/dry-run/SKILL.md` — the read-only dry-run skill contributors run on their own model.
- `skill.yaml` — skill metadata.
- `scripts/check-all.sh` — runs every test and check at once on your own computer; run it locally before you open a pull request.
- `scripts/doctor.py` — checks the whole setup, from Python to the last check-in, and gives one fix for each problem.
- `scripts/setup.py` — one command that makes `.venv`, installs `requirements.txt`, asks four questions, saves `config.json`, then runs `scripts/doctor.py`.
- `scripts/my_answers.py` — exports every day's answers, oldest first and word for word, into one new Markdown file only you can read.
- `scripts/pointer_block.py` — adds or removes one marked block in a file your assistant reads. The words are in `templates/pointer-block.txt`.
- `hosts/` — setup notes for each assistant, on top of `hosts/SETUP.md`.
- `scripts/install_skill.py` — links each folder in `install.skill_dirs` to this one, moves an older copy to `install.backup_dir`, and checks the links with `--check`.
- `evals/README.md` — how the skill evals work and how to run the prompt lists against a host model by hand.
- `evals/skill-evals.json` — eight trigger prompts, eight near-miss prompts, and a three-turn sample session.

## For contributors

- `CONTRIBUTING.md` — the steps to take before a pull request, and how to give feedback without code, generated from `templates/CONTRIBUTING.md.tmpl`.
- `.github/pull_request_template.md` — the pull request form with one checkbox and one receipt box for each step.
- `requirements-dev.txt` — the pinned SkillSpector version for contributors.
- `SECURITY.md` — how to report a security problem in private.
- `CHANGELOG.md` — what changed in each version, and what you have to do.
- `LICENSE` — the MIT license, generated from `templates/LICENSE.tmpl` and the SSOT.
- `templates/` — templates for `LICENSE`, `CONTRIBUTING.md`, `README.md`, `INSTALL.md`, `hosts/` and the safety scan page.
- `scripts/render_public.py` — writes the public pages from `templates/` and the SSOT, with a `--check` mode.
- `scripts/triadic.py` — checks that each doc is in its folder and writes the list of docs.
- `scripts/check-private.mjs` — the privacy gate: no personal paths, keys or emails in public files.
- `scripts/hero.py`, `scripts/showcase.py`, `scripts/demo_svg.py`, `scripts/art.py` — draw the pictures from the shared words and colors. `--check` finds a stale one.
- `scripts/github_about.py` — sets the line GitHub shows beside the repo name.
- `plugins/claude/`, `.claude-plugin/` — a small Claude Code plugin that sets the program up in its own folder.
- `scripts/space_screenshot.py` — a phone-width picture of your page on sample data. `visual/screens/` holds the two the front page uses.
- `scripts/check_skill_safety.py` — scans every `SKILL.md` with the pinned SkillSpector version.
- `visual/scan.json` — what SkillSpector said about each skill file and the whole folder. The front page and [the safety scan](safety-scan.md) read it.
- `scripts/check_skill_evals.py` — checks the eval file shape, duplicate prompts, and replays the sample session against real receipts.
- `scripts/check_triadic_copy.py` — notices when the published triADiC rule differs from the original.
- `scripts/pre-commit.sh` — the quick checks a commit must pass. `scripts/install_hook.sh` turns them on.
- `scripts/check-lint.sh` — looks for likely mistakes in the Python.
- `scripts/check-cold-boot.sh` — the widest check: a clean copy of the project runs a whole day by itself.
- `tests/` — synthetic-only baseline, registry/config, Space mirror, private file modes, turn envelope, reply obligation, voice adapter, playback confirmation, watchdog, repair/amendment, meta/control, and reopen/mirror integration acceptance tests; scripts/ carries the cold-boot conformance proof and final metrics generator.
- `tests/test_brand_colors.py` — checks the new brand tokens, the crown mark and page token use, and at least 4.5 to 1 contrast for text on the background and card colors.
- `lab/` — the test lab: made-up people use a throwaway copy of the program, and code checks what was saved. Start at `lab/README.md`.
- `.github/workflows/lab.yml` — runs the lab on every pull request, with no keys and no way to write here.
- `baseline/` — synthetic dialogue fixtures, event fields, and reproducible turn/dead-air baseline metrics (COA-1405).

## More examples

- `docs/4-explanation/evidence/adhd-dry-run/` — seven simulated ADHD users play one full day: profiles, sources, turn logs and ranked sticking points.

What was built, and why, is in [the decisions](../arc42/decisions.md).
