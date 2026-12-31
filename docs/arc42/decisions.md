# Decisions and the reasons for them

**What this is:** every product decision and rule from the build tickets, with the owner's words copied exactly.
**Why it exists:** the repository is the source of truth; the ticket tracker is only the work log.
**Benefits:** you can see what was decided, when, why, and what was left out, without any tracker account.
**How to use it:** find the topic below. Text in a quote block is copied word for word from the ticket named above it, except that a private example value or file path is left out. The newest decision wins.
**One next step:** before you change a behaviour, read its section here and the research it names in `docs/4-explanation/evidence/`.

Why the project exists, and choices made outside the tickets, are in [aim and principles](../4-explanation/aim-and-principles.md).

## Attribution

This project adapts Dan Koe's "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda's [breakdown](https://www.instagram.com/share/BAgcXOvWs7).

Ticket ids (COA-1403 and its children) are labels for where a line came from. Issue links inside copied text are written as plain ids. Times ending in Z are UTC.

## Spoken words, builder notes and why cards

**What this is:** the owner's design from a call on 2026-12-28.
**Why it exists:** so a fork cannot quietly break the structure or the way of talking.
**How to use it:** follow the five points below.
**One next step:** run `python3 scripts/check_spoken_copy.py`.

1. Every line the assistant reads aloud lives in the settings files under `ssot/`, never in code. Each line has a `spoken` field and a `builder_note` field. The loader hands code only `spoken`.
2. A local check, with the commit checks and no paid CI minutes, refuses builder-note signs, tool names, author names, banned words and lines typed into code.
3. [Anatomy of this repo](../4-explanation/anatomy-of-this-repo.md) names each part in plain words. Each settings file opens with the same short explanation.
4. Each language rule has a why card in `docs/4-explanation/why/` with its source and the research word for word.
5. Every refusal names the rule, its why card and the anatomy page.

Choices made while building it. This newer design replaces the older rule that question wording is never edited. NB2 now says "Pick up to three." instead of "(max 3)". Four research offers lost "just" or "need to"; the research wording is kept in each builder note. An older `config.json` with plain strings still loads. Research that was once in `docs/research/corpus/` is in `docs/4-explanation/evidence/`.

## The whole build

COA-1403, epic description, approved 2026-12-26:

> The owner approved Phase R on December 26, 2026, and the approved plan is the remediation plan version two dated December 26, 2026. The build makes the daily flow reliable enough to offer free for New Year promotion, and it keeps exact questions, verbatim answers, and append-only position as non-negotiables. The front-facing repository will present the Dan Koe framework and the Ariana Pineda Instagram breakdown up front with links, and it will state clearly that the entire repository was inspired by that framework.
>
> Every front-facing file and surface opens amnesiac with what this is, why it exists, its benefits, how to use it, one next step, and attribution links up front. No front-facing surface assumes reader memory or context.

COA-1404, ticket description, 2026-12-26:

> The front page states that the entire repository was inspired by that framework and that the question wording is an adaptation rather than verbatim source text.

COA-1416, public mirror at the end, 2026-12-27:

> GitLab stays the private working repository where the build happens. GitHub is the public mirror once the work is done. Mirror only after COA-1411 through COA-1416 are Done and merged on GitLab main. Before mirroring, verify no answers, secrets, or state files exist anywhere in history being pushed, and run the worker isolation check. Create the public GitHub repository under the owner's existing GitHub account with the same repository name, push main with full history, and verify the public URL loads and the README opens with the Dan Koe and Ariana Pineda attribution up front. Do not mirror early, and do not post to social media.

## Rules every ticket carries

COA-1420, 2026-12-27:

> LLM-agnostic framework (Oliver, 2026-12-27): this repo is an achievement framework, not an LLM harness. Build no model calls, host-specific SDKs, or prompt builder here. Recommended hosts are full-duplex interfaces (Claude Duo, ChatGPT DOTS, Grok Bot, Muse Bot); turn-based question hosts stay supported. It is for adults who need to ritualize, get help scheduling, and adhere to a framework with ADA accommodations.
>
> No reliance on human memory or context (Oliver, 2026-12-27): if any system depends on the human holding context or remembering to do it, it will not work. No step may require the person or a fresh agent to remember prior turns, hold context, or remember a follow-up command. State lives in files derived from the central SSOT; every emitted output/receipt says what happened and the one next step; every front-facing surface and doc touched opens amnesiac (what this is, why it exists, benefits, how to use, one next step, attribution links) and is usable cold. Reject and fix by construction any design that depends on human memory.
>
> No hardcoding; central SSOT spine: question wording, ids, keys, slots, counts, phases, and order live only in `registry.json` (`questions.json` symlink); timezone, schedule, paths, person, and presentation values live only in `config.example.json`/`config.json`; attribution and other shared strings live once in their canonical SSOT, and `setup.html`/Space mirror derive from them. New code reads values from the central SSOT and fails closed if missing; declare any new configurable value (marker text, lane names, thresholds) once in the central SSOT and read it from code/tests. Do not duplicate literals, counts, lists, or phrases in code or tests. Tests prove derivation by mutating a copy of the SSOT (pattern in `tests/test_registry.py`), and `flow/space_mirror.py --check`/`scripts/mirror_setup.py --check-only` keep drift 0.

## The test lab may call an AI; the program may not

Where it lives: `lab/`, `docs/4-explanation/how-we-test.md`

Oliver, 2026-12-30:

> But yes, separation, some sort of isolation within the repo.

> embrace ssot. keep ssot spine. no hardcoding

This narrows the COA-1420 line above, "Build no model calls, host-specific SDKs, or prompt builder here." It still holds for the program. Only `lab/` may start an AI, through any command the person running it picks. Normal setup and GitHub's checks never do. The lab's settings live in the `lab` section of `ssot/config.example.json`.

## One home for every value (the spine)

Where it lives: `ssot/`, `ssot/README.md`

COA-1424, 2026-12-27:

> Values live only in ssot/. Add fields in ssot/models.py. Read only through ssot/loader.py. No new SSOT file. Regenerate ssot/schema/.

COA-1423, 2026-12-27:

> The earlier ticket optimization put new values in a root `config.example.json` `launch` object. That kept values in one file but left the spine unnamed, unvalidated, and free to grow: unknown keys, alternate JSON/YAML files, or a second opener could drift. A named spine binds models before build, forbids unknown keys, freezes loaded values, gives one door for every read, and makes any schema growth show in a generated-schema diff.

## The state machine owns each turn

Where it lives: `flow/dialogue_state.py`, `flow/voice_adapter.py`, `docs/3-reference/dialogue-turn-envelope.md`

COA-1418, 2026-12-27:

> Gap from Oliver's 2026-12-27 clipping: the envelope exists (COA-1408) but nothing enforces it when the model speaks.
>
> Settled speaking-context rule (Oliver, 2026-12-27): "speaking context" is the host-neutral turn context the framework emits every turn — `dialogue_state` plus `turn_envelope` whose `next_action` carries `type`, `id`, `key`, and the exact registry `question`/action. Every `flow_runner.py` payload and `flow/voice_adapter.py` prompt already derives from that envelope. Any full-duplex host or turn-based host renders that emitted context as-is; the turn is pushed to the host every turn (no human or model remembering to fetch `--next`), the framework does not build a host prompt, and the model or host never has to hold prior turns in memory. The test asserts every turn's emitted context carries `next_action` (id, key, exact question) without an extra fetch. No new payload field is required: `flow_runner.attach_turn` already attaches `dialogue_state` and `turn_envelope.next_action` to every accepted JSON payload; context injection is proved by a regression test over all six modes (`--next`, `--status`, `--log`, `--partial`, `--skip`, `--nudge`), not by a new schema field or host prompt builder.
>
> Settled echo-check design (not an owner choice): add `check_spoken_echo(envelope, spoken_text)` in `flow/voice_adapter.py` beside `prompt_text_from_envelope`. It returns `{ok, text, repaired, mismatch}`; expected text comes only from `prompt_text_from_envelope`. Do not change `prompt_text_from_envelope`'s return contract: `playback_confirmation.reply_text` and `tests/test_voice_adapter.py::test_prompt_text_is_exact_registry_wording_for_all_questions` rely on exact question text and `text_sha256 == question_sha256`. Matched text passes unchanged; a mismatch returns the envelope's exact text with a mismatch record and `repaired: true`, never drifted text; applied before `start_generation`/`play` and importable by text hosts. Do not add a new spoken-text field to envelopes.
>
> Echo-check input (settled 2026-12-27 after the dry run): `_start_generation` and `generation_complete` carry no spoken text today. Accept an optional `spoken_text` field on the `turn` and `generation_complete` events, defaulting to `prompt_text_from_envelope(envelope)`; call `check_spoken_echo(envelope, spoken_text)` in `_start_generation` and when building `play`, and return the repaired text plus the mismatch record.

## Silence threshold and holding the current question

Where it lives: `ssot/config.example.json` `endpointing`, `flow/voice_adapter.py`. An earlier 800 ms default, a fixed 1600 ms decision, and the 2026-12-27 adaptive threshold below were replaced by the 2026-12-29 entry under "Turn end comes from the voice app".

COA-1419, 2026-12-27:

> Gap from Oliver's 2026-12-27 clipping (amendment one): reply obligations (COA-1409) guarantee a reply, not the right question; a meandering, branching answer lets the open slot fall out of context. Builds on COA-1409 (reply obligations), COA-1410 (endpointing), COA-1413 (repair/overflow/amendment records), COA-1414 (meta/control router). Scope decision (Oliver, 2026-12-27): 1419 stays scoped to the open-question hold and late additions; COA-1387 stays open for the missed-trigger seam.
>
> Endpoint-threshold decision (Oliver, 2026-12-27 21:52Z, "let's go with the corpus"): the turn-end silence threshold is adaptive, not a fixed 1600 ms. Declare an `endpointing` object in `ssot/config.example.json` with a frozen, extra-forbid Pydantic model in `ssot/models.py`: `base_ms: 2200`, `min_ms: 1200`, `max_ms: 3500`, `reflection_multiplier: 1.35`, `low_capacity_multiplier: 1.25`, `assent_multiplier: 0.8`, `dysfluency_extension_ms: 500`, and `turn_type_by_phase` mapping each registry phase to one of `reflection`, `check_in`, `assent`, `repair` (AM/PM lens phases map to `reflection`; the six daytime check-ins map to `check_in`). Validators: `min_ms <= base_ms <= max_ms`, all ints > 0, multipliers > 0, every registry phase mapped. Add `VoiceAdapter.endpoint_threshold_ms(turn_type, capacity_mode="FULL", dysfluency=False)` inside the existing `VoiceAdapter` class (no new `voice_adapter/` package; it would collide with `flow/voice_adapter.py`): start at `base_ms`; `reflection` multiplies by `reflection_multiplier`; `assent` multiplies by `assent_multiplier`; capacity `LIGHT` or `MINIMUM` multiplies by `low_capacity_multiplier`; `dysfluency` adds `dysfluency_extension_ms`; round, then clamp to `[min_ms, max_ms]`. Capacity mode is an input only here (default `FULL`); the capacity-mode feature itself is out of scope. Remove `DEFAULT_ENDPOINT_SILENCE_MS = 800`; the adapter computes the threshold per turn from config; a host override is allowed only when it is an integer >= the computed value (shorter refused with `VoiceAdapterError`). `registry.endpoint_silence_ms(config)` becomes a thin wrapper returning `endpointing.base_ms`. Reference-only: Oliver's corpus also returned sample Python for this; do not paste it (it has a syntax error, a deprecated Pydantic name and hardcoded defaults). `ssot/config.example.json` is embedded in `setup.html`; regenerate the mirror.
>
> Phase and mode mapping (settled 2026-12-27 after the dry run): `turn_type_by_phase` maps the `night_before` phase to `reflection`, like the AM/PM lens phases. `capacity_mode="REST"` returns `max_ms` (3500 ms), matching the capacity research attached to COA-1424.
>
> Late-addition decision (Oliver, 2026-12-27): late additions take an explicit `--key` and `--slot` that the host or router reads from `ssot/registry.json`. No auto-classification, and nothing comes from the human's memory.
>
> Scope decision (Oliver, 2026-12-27): 1419 covers the open-question hold and late additions only; COA-1387 stays open for the missed-trigger seam and is not absorbed or closed by this ticket.

## Turn end comes from the voice app (Oliver, 2026-12-29)

Where it lives: `ssot/config.example.json` `endpointing.min_speech_ms`, `flow/voice_adapter.py`.

The 2026-12-29 entry below replaces the 2026-12-27 adaptive endpoint-threshold decision above:

> Oliver, 2026-12-29: remove the custom adaptive 2200-3500 ms wait and use the voice app's own end-of-turn. A turn ends only when the voice app's `speech_stop` event arrives; silence frames never end a turn. Keep `min_speech_ms`.

`endpointing` now holds only `min_speech_ms`. The voice adapter has no adaptive threshold or silence threshold; `speech_stop` ends a real turn, and `speech_ms < min_speech_ms` still counts as a short noise burst that requeues the interrupted prompt. The silence counter no longer emits endpoints. `registry.endpoint_silence_ms()` and the onboarding payload's `endpoint_silence_ms` are removed, and capacity mode no longer changes the turn-end wait.

## A crisis goes to the person's own AI (Oliver, 2026-12-30)

> "I dont think that crisis is something we should have to manage. We should fall back to their ai in those cases."

The person's AI answers with its own safety guidance. This program only stops its questions until the person says resume. The phone page keeps one line and the help links, because no AI is there. This replaces the two lines further down that say the crisis protocol always wins.

## Marking framework turns, skips and honest wording

Where it lives: `flow/conformance.py`, `docs/3-reference/conformance.md`

COA-1420, 2026-12-27:

> Gap from Oliver's 2026-12-27 clipping: framework turns and free conversation are not distinguishable to the user, nothing checks a session against the registry, and the system can claim something is "logged" before it is.
>
> Provenance decision (Oliver, 2026-12-27): a framework turn carries `provenance: "framework"` and is spoken with the short lead-in `"Get What You Want question."` Both values live once in the central SSOT and are read by code and tests. Code shape: add `provenance` to `REQUIRED_ENVELOPE_FIELDS` and `validate_turn_envelope` in `flow/dialogue_state.py` (`REQUIRED_ENVELOPE_FIELDS`, `validate_turn_envelope`) and emit it from `compose_turn_envelope` on every runner envelope. Keep `next_action.question`, `prompt_text_from_envelope`, prompt record `text`/`text_sha256`, and `start_generation`/`play` command `text` byte-exact to the registry question (`prompt["text"] == info["question"]` and `text_sha256 == question_sha256` stay required by `tests/test_voice_adapter.py::test_prompt_text_is_exact_registry_wording_for_all_questions`). Carry `provenance` and the SSOT `spoken_lead_in` (`"Get What You Want question."`) as separate fields on the voice prompt record and `start_generation`/`play` commands (the prompt record built on `turn`, `_start_generation`, and the `play` command builder) so hosts speak the lead-in then the exact text; never prepend the lead-in to `text`.
>
> Conformance decision (Oliver, 2026-12-27): conformance reads the answers file plus `.reply-obligations/receipts.json`. A deliberate `--skip` is logged as `"skipped"` and passes ("everything's data"); only a question with no logged answer and no skip fails. Code anchors: `flow_runner.skip_answer` appends `### <id> <key> — skipped (no answer)` (`flow_runner.skip_answer`); `reply_obligations.parse_answer_blocks` parses that block as `kind: "skip"` (in `reply_obligations._parse_block`), not `skipped`; receipts record mode `skip` / outcome `question_skipped`. The conformance report's question status label is `"skipped"` for that case (passing); missing answer and no skip is the only failure.

## Commitments: ledger, assent, lanes, receipts, stalls

Where it lives: `flow/commitment_ledger.py`, `docs/3-reference/commitment-ledger.md`. The stalled-item decision replaced an earlier fallback-channel notice.

COA-1421, 2026-12-27:

> Gap from Oliver's 2026-12-27 clipping (amendment two): deterministic commitment-to-action closure with prospective memory offloading; nothing a check-in commits to should live only in conversation.
>
> Trigger decision (Oliver, 2026-12-27): commitment extraction runs automatically after every accepted `--log` commit, with provenance naming the source question.
>
> Extraction and assent decision (Oliver, 2026-12-27): items are extracted from the structured action fields (`eve_lens_daily` `action`, `nb_nonnegotiables` `nonnegotiable`) and from lines starting with the declared `ACTION:` marker. Other promise-like statements are not logged silently; they go into an assent loop where the host asks `"Sounds like you're committing to X. Log it?"` and logs the item only on a yes. Field names, marker, and prompt text come from the central SSOT.
>
> Lane and calendar decision (Oliver, 2026-12-27): v1 writes every item to the outstanding-items ledger tagged with its lane (`do-now`, `calendar`, `decide`, `park`). It makes no live calendar or Decide call, and outside actions wait behind an approval flag. Mark calendar booking as a stopgap, to be bolted on later through an outside API. Lane names come from the central SSOT.
>
> Receipt decision (Oliver, 2026-12-27): an item closes on the existing receipt shape (`confirmed: true`, `message_id`, `text_sha256`) or an owner confirmation receipt. <!-- stops-ignore-line: copied from the ticket, a record and not a new rule -->
>
> Stalled-item decision (Oliver, 2026-12-27 21:57Z, superseding the earlier fallback-channel escalation): the six daily check-ins are the system's only pressure ("we've already got the 6 annoyances... we should move to the carrot when things are dropped"). Stalled still means past due or 3 days without movement (threshold `commitment_stall_days` declared once in the central SSOT). A stalled item gets `state: "stalled"` and a `stalled_at` timestamp and nothing else: no escalation notice, no extra ping, no fallback-channel send, no overdue label, no debt counter. Expose `flow/commitment_ledger.py stalled --answers-dir DIR` returning stalled items oldest-first so the next scheduled check-in can carry one 2-minute micro-action offer. The micro-action offer, its wording, the offer cap, quiet parking and task-type avoidance tracking are a separate follow-up ticket; this ticket only flags and lists.

## Low dopamine: the model listens, the machine owns the check-ins

Where it lives: `references/low-dopamine-playbook.md`, `flow/playbook.py`, `SKILL.md`

COA-1424, 2026-12-27:

> Oliver, 2026-12-27 21:59Z: "I haven't seen us put anything in about like what we do for when dopamine is low... some of these things... are not all so deterministic. LLM's going to have to glean context, like if the person says I'm stuck." The state machine owns the six check-ins; the model only listens, picks and offers. Research source: the attached Linear document "Low-dopamine intervention playbook (Oliver's NotebookLM ADHD corpus)". It is Oliver's content: copy it, do not soften, doubt or drop claims.
>
> The person always chooses. Nothing is logged without their yes. Interventions are always a carrot; the six check-ins stay the only pressure.
>
> Voice-first v1: playbook items that need a screen (1-tap buttons, the "Spin for Entry" button, a visual breathing pacer) ship as spoken equivalents only; the screen versions are v2. Audio is never auto-played.
>
> The crisis protocol text and resources are copied exactly from the playbook and always win over any other rule.
>
> Per-turn load (added 2026-12-27 23:05Z): the live voice model never holds the whole playbook. `SKILL.md` stays short and holds only the run loop and when to ask for help. On a stuck or low moment the skill calls `python3 flow/playbook.py block --state STATE_ID`, which prints only that state's block and its fitting interventions from the SSOT; the crisis protocol is the one block always in the skill. Code, not the model, decides which block.
>
> Intervention ids are the playbook's own 12 (`shrinking_task`, `movement_body`, `music_sound`, `novelty_gamifying`, `interest_urgency_hooks`, `body_doubling`, `temptation_bundling`, `changing_location`, `sensory_regulation`, `self_compassion_lapse`, `rest_valid_choice`, `vent_vault_intercept`). COA-1427 adds three more (`ugly_draft`, `transition_buffer`, `vault_parking`) to this same list; it does not make a second list.
>
> Live model budget (2026-12-27 dry run): the always-loaded set is `SKILL.md` plus `skill.yaml` (`include_in_prompt: true`). Declare the budget once in the SSOT as the size installed today, 14,850 bytes (about 3,700 tokens) for both files together, and add a test that fails when the repo's `SKILL.md` plus `skill.yaml` exceed it, naming the size and the fix (move detail into `references/`).
>
> Add a banned-word check: every framework-authored spoken string shipped in the SSOT is scanned against the banned list; text copied word for word from the attached playbook (whose offers contain banned words such as `just` and `need to`) is Oliver's research and is exempt from rewording and scanning; the test fails naming the string and its replacement.

## Capacity mode

Where it lives: `flow/capacity.py`, research in [research/corpus/capacity-mode.md](../4-explanation/evidence/capacity-mode.md)

COA-1424, 2026-12-27:

> Capacity mode (approved by Oliver 2026-12-27 23:16Z; research: attached document "Capacity mode step-down (Oliver's NotebookLM ADHD corpus)"): add a `capacity_state` table to `flow/store.py` (COA-1428) as a migration step (mode `FULL`, `LIGHT`, `MINIMUM` or `REST`; `updated_at`; `trigger_reason`), default `FULL` when no row exists. Add `flow/capacity.py`: `current` prints the mode; `offer --state STATE_ID --confidence C` returns the step-down offer or nothing, by the research's rules (only `tired_depleted` or `shutdown_numb`, confidence at or above the SSOT cut-off 0.80, `FULL` to `LIGHT` or `LIGHT` to `MINIMUM` on `tired_depleted`, any mode to `MINIMUM` on `shutdown_numb`, no offer from `MINIMUM` or `REST`); `set --mode M --confirmed yes` writes it and refuses without yes. The offer lines, the cut-off and the step map live in the SSOT and pass the banned-word check (the research's "Should we drop into Minimum Mode?" uses a banned word; reword it declaratively in the SSOT, keeping its meaning). The mode returns to `FULL` at the first check-in of the next day, since every offer says "for the rest of the day".
>
> Wire capacity downstream through existing code only: the voice adapter passes `flow/capacity.py current` into `VoiceAdapter.endpoint_threshold_ms` from COA-1419, never its own table of milliseconds (the research's `TurnEnvelopeLoader` hardcodes 2200, 2750 and 3500; do not copy it). In `LIGHT` or `MINIMUM`, `flow/playbook.py block` lists rest and `shrinking_task` first.
>
> Fixed decisions win over the research here: the six check-ins still run in every mode with their exact registry wording (COA-1418); lower modes shorten only the model's own extra talk and offers. No mode auto-parks or changes ledger items; a ledger change still needs the person's yes (COA-1421). `REST` is set only when the person asks for it in their own words.

## Unschedule, the six check-ins, the day off and the 90-day reset

Where it lives: `flow/unschedule.py`, `docs/3-reference/unschedule.md`, `ssot/registry.json` `onboarding`, research in [research/corpus/unschedule-and-guilt-free-play.md](../4-explanation/evidence/unschedule-and-guilt-free-play.md) and [research/corpus/onboarding-breaks-day-off-reset.md](../4-explanation/evidence/onboarding-breaks-day-off-reset.md)

COA-1425, 2026-12-27:

> Oliver, 2026-12-27 22:02Z (voice): Dan Koe's system "doesn't really... there's not really space for your day to day items. Like it's never going to ask you what time do you have to be at work every day... I think that would hamper the system." "In order to have guilt-free play, you've got to give it the same gravitas that you give your workday... So you schedule it first." "The onboarding has to be like a thing that you could reset. Because... you have different seasons... Maybe you're a teacher. Maybe you got the summer off... what are you doing for the next 90 days." Research: the attached Linear document "Unschedule and guilt-free play (Oliver's NotebookLM ADHD corpus)". It is Oliver's content: follow it, do not soften it.
>
> The six daily check-ins stay exactly as they are (Oliver, 2026-12-27: "a core part of the plan"). This ticket adds onboarding and calendar structure around them; it does not change their wording, order or count.
>
> Oliver's guilt-free play rules, binding: (1) play is scheduled before any work; (2) at least 1 hour of play per day and 1 full day off per week; (3) play is never conditional and never cancelled to catch up; (4) play blocks carry explicit labels as official appointments; (5) every completed work sprint is followed immediately by a short break or reward (Premack principle); (6) play favors restorative Green Zone activities.
>
> Unschedule rules, binding: future work is never pre-booked; work is logged retroactively after effort happens; the unit is 30 minutes, with a 2 to 5 minute honest start counted as a win; unworked time expires silently with no overdue badge, missed list or streak counter.
>
> Add the onboarding questions to `ssot/registry.json` as a new top-level `onboarding` section with its own model in `ssot/models.py`, not inside the daily `questions` list. Four questions, one per turn, word for word from the attached research (Oliver approved 2026-12-27): 1) "Before we talk about work or schedules, what times do you choose for sleep, meals, and daily self-care this season?" 2) "What fixed commitments, work shifts, or commutes are locked into your schedule for the next 90 days?" 3) "What guilt-free play, exercise, or hobbies will you defend for at least one hour every day?" 4) "Which day of the week do you claim as your full day off for complete rest and recovery?" No work question. Onboarding turns use the stored capacity mode (COA-1424) for endpointing like any other turn. Keeping them out of `questions` leaves `approved_totals` (30 questions, 27 slots, 12 slot questions) and everything that checks it unchanged: `tests/test_registry.py`, `tests/test_dialogue_turn.py`, `tests/test_space_mirror.py`, `scripts/cold_boot_conformance.py`, `scripts/final_metrics.py` and `flow/registry.py`'s approved-totals check (verified by the 2026-12-27 dry run). Add a test that adding onboarding questions leaves `approved_totals` and the Space contract unchanged. The four questions pass the banned-word check.
>
> Day off (Oliver, 2026-12-27: pause, per the research): on the person's chosen day off, the six check-ins pause entirely. The scheduler skips them that day, and nothing is counted as missed. One text status line goes out at the SSOT time `day_off.standby_line_time` (08:30 per the research): "Today is your guaranteed day off. System on standby, zero check-ins, zero backlog, zero debt. Enjoy your rest." The six check-ins run unchanged on every other day.
>
> 90-day reset (per the research, Gold Blocks left out by Oliver's decision): `reset` archives unworked voids and past commitment slots with no overdue lists or streak counts; speaks the wins summary of quality hours worked and hours of guilt-free play only, using the research's re-entry script ("90-day season complete! You stamped \[X\] quality hours and banked \[Y\] hours of guilt-free play. The past season is safely archived, zero debt carried forward. Ready to set your open voids and guilt-free play for the next 90 days?"); projects not carried forward move to a list labeled "Intentionally Parked to Conserve Energy"; then onboarding runs again. <!-- stops-ignore-line: copied from the ticket, a record and not a new rule -->
>
> Calendar booking is a stopgap: v1 writes no live calendar events; it stores the season and prints it.
>
> Day off (Oliver, 2026-12-27, "Yes, add it"): the six check-ins pause on the person's chosen day off, with one standby line, per the attached research. They run on every other day.

COA-1422, 2026-12-27:

> Keep the first-name origin story and genericize the personal example values: update `ssot/config.example.json` (`person.name` to `Alex`, `person.host` to `your assistant`, and `_about.how_to_use`/`_about.why_it_exists` mentioning Oliver/Muse), `SKILL.md` pet reference, `INSTALL.md` example note, and any docs/tests carrying them. The six daytime check-in times are not personal: they are Dan Koe's original "Interrupting Autopilot" schedule (11:00am, 1:30pm, 3:15pm, 5:00pm, 7:30pm, 9:00pm; [letters.thedankoe.com](<http://letters.thedankoe.com>), "How to fix your entire life in 1 day", read 2026-12-27) and match the registry keys `day_1100`..`day_2100`, so keep them, credit them in the README, and leave every other `schedule` value and `space.slug` as on main (Oliver, 2026-12-27: "follow that for the 6 for when they run"). Leave canonical `ssot/registry.json` question wording unchanged; regenerate `setup.html` with `python3 scripts/mirror_setup.py` and verify `python3 scripts/mirror_setup.py --check-only`; audit `git ls-files` and confirm no secrets, answer files, `.reply-obligations/`, `config.json`, `.env`, state, or owner-only data are tracked.

## Micro-actions: a carrot when things drop

Where it lives: `flow/micro_sequence.py`, `docs/3-reference/micro-sequence.md`, research in [research/corpus/micro-sequencing.md](../4-explanation/evidence/micro-sequencing.md)

COA-1426, 2026-12-27:

> Oliver, 2026-12-27 21:57Z: "we've already got the 6 annoyances. I don't think that we should open with, hey, we're going to annoy you some more... we should move to the carrot when things are dropped, so we offer like the micro actions." Research: the attached Linear document "Micro-sequencing architecture (Oliver's NotebookLM ADHD corpus)". It is Oliver's content: follow it. Its sample Python is reference only, not to paste (`get_phase_4_spoken_prompt` reads `plan.steps` as one step, and phrases and thresholds are hardcoded).
>
> No added pressure: no extra pings, notices, overdue labels or counters. A micro-action offer rides only on an existing scheduled check-in or a stuck moment the person voices.
>
> LLM-agnostic: code never calls a model. The skill (its own ticket) lets the host model propose steps; code validates, stores and speaks them. The person confirms the plan with a yes.
>
> Capacity mode is read with `flow/capacity.py current` from COA-1424 (stored through `flow/store.py`, default `FULL`). Energy quadrant has no source yet, so it is passed as `none`. With quadrant `none`, trigger 5 fires on capacity alone: whenever capacity is `LIGHT` or `MINIMUM` and a ledger item is being worked. The research's quadrant test (`YELLOW_DRAIN_ADMIN`, `RED_HIGH_DEMAND`) applies only once a ticket adds a quadrant source. Tests cover both: `none` with `LIGHT` fires; `none` with `FULL` does not.

## Task types that get avoided

Where it lives: `flow/task_types.py`, `docs/3-reference/task-types.md`, research in [research/corpus/task-type-avoidance.md](../4-explanation/evidence/task-type-avoidance.md)

COA-1427, 2026-12-27:

> Oliver, 2026-12-27 21:58Z: "our statefulness starts to look at like what task types we avoid. So we could kind of have that conversation of like, what about this task? Is so prohibitive." Research: the attached Linear document "Task-type avoidance tracking (Oliver's NotebookLM ADHD corpus)". It is Oliver's content: follow it.
>
> Fixed decisions win over the research where they differ: the six daily check-ins stay (the research's "3 pushes a day" rule does not apply); ledger stall and expiry rules stay as COA-1421 sets them; no reward tokens or PX are in scope.
>
> SSOT holds rules, not personal data: the 7 type ids, keyword arrays, 0.75 confidence cut-off, 3 drops in 14 days, 7-day question cadence, question wording, skip line and the type-to-intervention matrix go in `ssot/config.example.json`. Per-person tags, drop events and the last-asked time live only in the person's SQLite store through `flow/store.py` (COA-1428), as a new migration step. Drop counts are computed by a store query over the window, never stored as a running counter.
>
> Intervention ids (updated 2026-12-27 23:05Z): the matrix uses the playbook ids from COA-1424. Research names map as: `micro_sequencing` = `shrinking_task`, `vent_vault` = `vent_vault_intercept`, `dopamine_roulette` = `novelty_gamifying`, `body_doubling` = `body_doubling`. The research's `ugly_draft`, `transition_buffer` and `vault_parking` are not in the playbook: add them to the one intervention list declared in COA-1424, not as a second list. The research gives each only a name and a one-line strategy (attached document, enum and strategy lines). Take the id, fitting task type and the one-line strategy from it word for word; the builder writes the steps and the spoken offer from that one line, following the same shape as the playbook's other entries, through the social content pipeline copy gate and COA-1424's banned-word check, and marks each of those three entries `source: authored` in the SSOT so they are easy to find and replace.
>
> No tag is saved without the person's yes. Drop counts are never shown as badges, lists or labels.
>
> Voice-first v1: the 1-tap buttons are spoken one-word choices ("Admin, Big Task, or Social?"); screen buttons are v2.
>
> Crisis cues route to the playbook's crisis protocol, which always wins.

## The database

Where it lives: `flow/store.py`, `docs/3-reference/store.md`, research in [research/corpus/database-and-retrieval.md](../4-explanation/evidence/database-and-retrieval.md)

COA-1428, 2026-12-27:

> Oliver, 2026-12-27 22:32Z: "One thing I havent heard much about is database and retrieval". Each ticket so far kept its own JSON files under the answers folder, and nothing could read across them. The pattern checks need cross-file questions ("admin drops in the last 14 days", "what did I say about this last week"). Research: the attached Linear document "Database and retrieval (Oliver's NotebookLM ADHD corpus)". It is Oliver's content: follow it. Its sample code is reference only; the notes below say where it must change to fit this repo.
>
> Python stdlib `sqlite3` only; no ORM, no server, no new dependency. WAL mode, foreign keys on.
>
> The answers files stay the authority for answers (COA-1421). The `checkin_answers` table is a derived search index: written after each answers-file commit and rebuildable at any time with `flow/store.py reindex`. When they differ, the answers file wins. Reply receipts stay in `reply_obligations.ObligationStore`; this ticket does not move them.
>
> History is never erased by a cascade: no `ON DELETE CASCADE` on event tables. Nothing in the store is ever shown as a count, badge or streak.
>
> Retrieval is deterministic and LLM-agnostic. Full-text search over answers uses SQLite FTS5, kept in sync by triggers. No embeddings in v1.
>
> Leave out fields and enums Oliver has not decided: `gold_blocks_earned` and PX rewards, `energy_quadrant`, `sentiment_score`, `honest_start_stamped`. Ledger, task-type and season tables belong to their own tickets.

## Name, taglines, positioning and launch

Where it lives: `ssot/config.example.json` `launch`, `README.md`, vote results in [research/tagline-tests.md](../4-explanation/evidence/tagline-tests.md)

COA-1422, 2026-12-27:

> Oliver's intent (2026-12-27, voice): offer it free for New Year's as an achievement framework tied to Rel8r and Coach Hype. The README tells his real story: the viral Dan Koe alarm framework (via Ariana Pineda) did not work for a hyperverbal ADHD and autistic person, so he built a conversational, stateful version. It must make clear to developers that this is task-oriented dialogue management, not a prompt that asks seven questions. Owner clarification (2026-12-27): this is a productized New Year's resolutions product launching January 1, with social proof already in its system origins; its origin hook in Oliver's words is quoted verbatim in Constraints.
>
> LLM-agnostic framework (Oliver, 2026-12-27): this repo is an achievement framework, not an LLM harness. Build no model calls, host-specific SDKs, or prompt builder here. Recommended hosts are full-duplex interfaces (Claude Duo, ChatGPT DOTS, Grok Bot, Muse Bot); turn-based question hosts stay supported. It is for adults who need to ritualize, get help scheduling, and adhere to a framework with ADA accommodations.
>
> Name, tagline and companion (Oliver, 2026-12-27): the product name stays "Get What You Want". Taglines, set by the AI reader panels of 2026-12-27 (local model, ChatGPT and Gemini; results in the panel comment on this ticket and in COA-1430): the README, repo and site use `Get What You Want: Dan Koe's "fix your life in 1 day," rebuilt to stick.` (won overall, 10 to 6, and with Koe readers and developers). The New Year's launch posts use `Fix your life in one day. Get what you want all year.` with `Built on Dan Koe's framework, via Ariana Pineda.` under it (New Year's resolution readers picked it 4 of 4). Both carry the second line `Free, open-source, voice-first. Built for ADHD brains.` (suggested by every panel run; untested). The tagline names Dan Koe's viral X article "How to fix your entire life in 1 day" (via Ariana Pineda) as the hook, credited, and never presents the product as Dan Koe's own. The voice companion is named GeeViz (Grand Vizier, gee whiz, Jeeves); the skill accepts "Gee whiz" as a spoken alias. Store the name, both taglines, the second line and the companion name once in the SSOT (`launch`) and read them through `ssot/loader.py`. The README and launch copy use the origin hook with the article title in front, e.g. "Dan Koe's 'How to fix your entire life in 1 day' went viral. I tried it. And here's what happened." All of it goes through the social content pipeline copy gate.
>
> Positioning for README and launch copy (Oliver, 2026-12-27): present it as a productized New Year's resolutions product launching January 1, 2027, with social proof already in its system origins (the viral Dan Koe framework via Ariana Pineda) — and to developers as an LLM-agnostic achievement framework, not a full LLM harness, recommended with full-duplex interfaces (Claude Duo, ChatGPT DOTS, Grok Bot, Muse Bot) and compatible with turn-based questions, for adults who need to ritualize, get help scheduling, and adhere to a framework with ADA accommodations.
>
> Approved README statements and origin hook (Oliver, 2026-12-27; use the two Duet statements word for word): Technical statement: "Get What You Want is a voice-first, task-oriented dialogue system that runs a daily identity practice adapted from Dan Koe's framework, by way of Ariana Pineda. A deterministic state machine owns the dialogue policy, not the language model. It tracks dialogue state against a canonical question registry, picks the next action, and hands the model a turn envelope to say. Each question becomes a durable reply obligation held in an outbox until it's answered or repaired, so an open slot survives branching answers, meta-talk and interruptions. The voice layer handles endpointing and barge-in, confirms playback, and falls back to another channel, with watchdogs on delivery and response. Late additions are amendment records against the right slot, never silent edits. Each turn carries provenance marking that separates framework from conversation, and a conformance check verifies the session log against the registry. The runner's next step is injected into context by construction, so nothing relies on the model's memory. After each check-in, commitment-to-action closure pulls out action items, reconciles them against one outstanding-items ledger, and binds each one to do now, calendar, decide or park, with approval gating, and closes it only with a receipt. Idempotent operations and cold-boot portability let any fresh agent resume from saved state alone." Plain-language statement: "You talk, and it listens. It asks the day's questions out loud and lets you wander, because the plan lives in a rulebook and a record, not in the AI's memory. It always comes back to the question you left open, catches what you add late, and never says something is saved until it is. When you finish, everything you said you'd do becomes a short list: do it now, put it on the calendar, decide it, or park it. Nothing lives only in the conversation, so neither you nor the AI has to remember it." Origin hook in Oliver's words: "I tried it. And here's what happened. And here's what I did about the parts that didn't work for me." The viral Dan Koe framework (via Ariana Pineda) is the origin social proof, with credits up front.
>
> Links and on-ramp decision (Oliver, 2026-12-27): Rel8r is [https://rel8r.me](<https://rel8r.me>) and Coach Hype is [https://coachhype.com](<https://coachhype.com>). Add a short, friendly on-ramp section in this order: Flourishing Engine, The Antidote, Rel8r ([rel8r.me](<http://rel8r.me>)), Continuity Bible. Each appears only where it fits. Take each product's public URL from its own repo or SSOT (the four URLs and sources are in Current state); if a product has no public URL, name it without a link and list it in the report — none is missing. Product names and links are declared once in the central SSOT and read by README/walkthroughs/tests; no duplicated literals.
>
> Seed and walkthrough decision (Oliver, 2026-12-27): the example seed data and walkthroughs demonstrate the tool with narrow examples. Each walkthrough shows one small real problem, and its solution is downloading and setting up one of Oliver's products (for example, a problem the Antidote solves ends with setting up the Antidote, and one the Flourishing Engine solves ends with setting up the Flourishing Engine). Seed one narrow walkthrough per product, in the on-ramp order above (Flourishing Engine, The Antidote, Rel8r, Continuity Bible). Product names and links come from the central SSOT. All README and walkthrough copy loads and follows the social content pipeline skill.
>
> Personal-data decision (Oliver, 2026-12-27): keep the first-name origin story. Genericize all example-only values — the person name in `ssot/config.example.json` (`person.name`, currently `Oliver`, including the `_about.how_to_use` and `_about.why_it_exists` values that mention Oliver/Muse), the host name (`person.host`), the pet reference (`SKILL.md` [private example removed]), and the sample schedule (`schedule` object times). Answers, state, config, and secrets stay out. Code anchors: update `ssot/config.example.json` (`_about`, `person.host`, `person.name`, `schedule`), `SKILL.md` pet reference, `INSTALL.md` example note, any docs/tests carrying those values, and regenerate embedded `setup.html` (`python3 scripts/mirror_setup.py` / `--check-only`). Keep canonical `ssot/registry.json` question wording unchanged (exact-wording SSOT); do not edit question strings.
>
> Launch-done decision (Oliver, 2026-12-27): launch is done when the README is merged to GitLab `main` and pushed to the GitHub mirror by 11:59 PM America/New_York on 2026-12-31. The launch copy passes the social content pipeline gate, Oliver approves it, and it is queued through the `social-scheduler-ops` skill for January 1, 2027. Nothing depends on Oliver posting by hand. <!-- stops-ignore-line: copied from the ticket, a record and not a new rule -->

## Public front door, license and contributor kit

Where it lives: `LICENSE`, `CONTRIBUTING.md`, `skills/dry-run/SKILL.md`, `tests/test_docs_amnesiac.py`

COA-1429, 2026-12-27:

> Oliver's intent (2026-12-27): "the README and the front of the repo is exceedingly easy to access, visual, and is made for the lay person, but is guardrailed by the highest level. We intentionally broadcast that we're trying to follow Carpathian principles ... We're going to use the MIT license. We're going to use the skill specter score ... we encourage others to give feedback, and we include, so that dry run that you gave, we offer that dry run as a skill suggestion. We give them a toolkit for what they should do before they submit something to us as a PR ... the amnesiac protocol needs to be propagated through the whole repo ... we are a neurodivergent repo. We're assuming that no one knows anything and we don't have ego. But also ... We didn't come to play."
>
> Credit exactly: say the four rules come from Forrest Chang's repo based on Andrej Karpathy's posts. Never say Karpathy wrote them or endorses this repo.
>
> License: MIT. `LICENSE` holds the standard MIT text with copyright holder and year read from the SSOT (add `launch.license_holder` and `launch.license_year` to `ssot/models.py` and `ssot/config.example.json`); the README states it. Values (Oliver, 2026-12-27): `launch.license_holder: "Coach Hype LLC"`, `launch.license_year: 2026` (the year the repo was first published).
>
> SkillSpector: pin the exact version you run (latest release on PyPI at build time) in `requirements-dev.txt`. Scan every `SKILL.md` in the repo with the command its README gives. Target score is 0; if it isn't 0, fix the skill, not the scanner settings. README shows the score, the pinned version and the date, read from the SSOT (`launch.skillspector_version`, `launch.skillspector_score`, `launch.skillspector_date`).
>
> Amnesiac Protocol on every doc: every tracked `.md` file outside `tests/` fixtures and `baseline/fixtures/` opens with the sections what this is, why it exists, benefits, how to use it, one next step. The heading names live once in the SSOT (`docs.amnesiac_headings`), never in the test.
>
> Tone: a neurodivergent repo that assumes nobody knows anything and carries no ego, held to the highest bar. Lay-first README; technical depth stays one link away. No ad-copy register.
>
> The dry-run skill is generic: no owner paths, Linear workspace, ticket ids, personal details or the held-out audit. The held-out audit for COA-1418 to COA-1421 never enters the repo, the skill, CONTRIBUTING or any prompt.
>
> No GitHub Actions minutes: every check runs locally (CI is local).

## The front page reads like a product (Oliver, 2026-12-31)

> "It still needs to be more graphical and demonstrative, showcasing photos initially where the user sees them."

> "when people click those other repos, it takes them back, links them into other pages in the GitHub, and it's confusing"

> "completely inclusive but not exclusive"

What changed, and how to undo it:

- **Pictures first.** The page opens on the real screens with made-up answers. `scripts/showcase.py` draws the rest from `ssot/`, one wide and one for a phone.
- **Other products are separate.** The four walkthrough pages and their four example pages are gone. "More from Coach Hype" links each product's own site. This replaces the on-ramp and walkthrough decisions of 2026-12-27 further down. To bring a page back: `git show bccc3c1:docs/2-how-to/rel8r.md`, and the same for the others.
- **Queer on purpose, built for everybody.** The section stays, and names more people. The banner's colors did not change. The line that said it passes through one flag is gone, because it read as if the product were for one group.
- **From a character to a crown.** The six characters are Robert Moore and Douglas Gillette's names for immature patterns. The New Year's examples are ours. The reader picks King, Queen or Sovereign.
- **Fair to Jung, Moore and Gillette.** "Not tested research" was too broad. The page now says who they are, what has been tested (Jungian therapy, in studies without a control group), what is still argued about (archetypes), and what nobody has tested (this use of them).
- **The scan is shown whole.** The four files an AI reads score 0. The whole folder scores 100, the worst. The page shows both, and [the safety scan](../3-reference/safety-scan.md) says what we found.

## What was left out on purpose

Each item was in the research or an earlier draft and was not built. The research files keep it as written.

| Left out | Why, per the tickets |
|---|---|
| Gold Blocks and PX reward tokens | Not decided, and left out of the 90-day reset summary (COA-1425, COA-1426, COA-1428) |
| Energy quadrants (`energy_quadrant`, `task_energy_quadrant`) | Undecided and no source yet, so micro-sequencing passes `none` (COA-1424, COA-1426) |
| `sentiment_score`, `honest_start_stamped`, `reward_stamped` | Undecided fields (COA-1424, COA-1428) |
| The research's "3 pushes a day" rule | The six check-ins stay (COA-1427) |
| Screen buttons, "Spin for Entry", visual breathing pacer | Voice-first v1 ships spoken versions; screens are v2 (COA-1424, COA-1427) |
| Live calendar or Decide calls | Stopgap: items are only tagged; an outside API can be added later (COA-1421, COA-1425) |
| Embeddings search | None in v1 (COA-1428) |
| Model calls, host SDKs, a prompt builder | This is a framework, not an LLM harness (COA-1420) |
| Stalled-item notices, overdue labels, counters | The six check-ins are the only pressure (COA-1421) |
| Automatic guessing of which slot a late answer belongs to | The host passes `--key` and `--slot` (COA-1419) |
| The research's sample Python | Reference only; it has errors and hardcoded values (COA-1419, COA-1426, COA-1428) |
