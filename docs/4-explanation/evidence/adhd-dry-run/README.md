# A simulated first day with seven ADHD users

**What this is:** one full day of the flow, played by seven simulated users, and where each got stuck. No real person took part (`simulated: true`).
**Why it exists:** to find where the flow loses people before a real person hits it.
**Benefits:** you can see the failing turn, the words on both sides, and the line of code behind it.
**How to use it:** read the ranked list below. For the words of any turn, open the files under Evidence.
**One next step:** pick one ranked item and reproduce it at the line it names.

Product tested: main at `b7090e9`, on throwaway copies with throwaway data. File and line numbers below are for that commit.

**Checked again at `93fba1f` (2026-12-28):** `flow_runner.py`, `commitment_ledger.py` and `repair_amend.py` are unchanged; `watchdog.py` only moved its wording into the settings; the router still saves "Can we stop for a minute.", "Why do you need this?" and three like them as answers. Items 7 and 10 cite settings that have since moved.

**Since then:** version 3.0.0 moved every program file named here except `flow_runner.py` into `flow/`, and the docs into new folders. What they do did not change, so these findings still stood then. Version 3.1.0 fixed seven of them; [the changelog](../../../../CHANGELOG.md) lists which.

## The answer in short

- Every run got to the end of the 30 questions only because the session was told to carry on. Each session named a turn where its person would have quit.
- The biggest faults are not the questions. They are what happens when the person does not answer cleanly: silence, a day off, "pause", a late answer, a correction.

## Profiles

Built from the project's ADHD research library. The answer is kept word for word in [profiles.md](profiles.md), with the sources for its citation numbers in [sources.md](sources.md).

| Name | Type |
|---|---|
| Elena | Inattentive, slow processing |
| Marcus | Combined, rejection sensitivity, perfectionism |
| Sam | AuDHD, demand avoidance, sensory overload |
| Devon | Night owl, delayed sleep |
| Chloe | Inattentive, hormone-linked swings |
| Alex | Combined, entrepreneur, hates admin |
| Priya | Inattentive, working memory, time blindness |

## Day log summary

"Quit" is the playing session's judgement from the card. Jev is a separate yes/no judge (jev-1.14.0).

| Profile | Turns | Would quit at | What tipped it | Jev peak quit chance | Jev mean keep-going |
|---|---|---|---|---|---|
| Elena | 52 | 12 (09:28) | four-part ten-year question while blank | 0.47 | 0.43 |
| Marcus | 48 | 29 (19:40) | "Is this going to tell me I failed?" | 0.52 | 0.51 |
| Sam | 53 | 34 (15:19) | same question three more times, then "check the speaker" | 0.73 | 0.43 |
| Devon | 51 | 31 (drop at 14) | asked the identity question a third time | 0.45 | 0.60 |
| Chloe | 53 | 32 (13:35) | went quiet after Minimum mode, got the question five times | 0.56 | 0.52 |
| Alex | 48 | 15 (morning) | asked again for missing parts | 0.38 | 0.64 |
| Priya | 54 | 38 (20:45) | "didn't I tell you this morning?" | 0.56 | 0.52 |

**Read the Jev numbers as a ranking, not a verdict.** They are not calibrated on any real rows. Only Sam crossed the 0.70 pass line for quitting. Jev rated these questions lowest for "keeps going", across five profiles each: 15:15, 17:00, "who is already living the future you want", the embarrassing-reason question, and the protecting question.

## Sticking points, ranked

Ranked by how many of the seven hit it, then how badly. Severity 3 means likely quit, or data wrong or lost.

### 1. The day off still asks a question (7 of 7, severity 3)
- Turn: Elena 51, Sunday.
- System: "What is the dull, persistent dissatisfaction you have learned to tolerate?" Person: "...it's Sunday."
- `--next` has no day-off check and the silence timer re-sends what it asked. Only `--nudge` knows the day off, and the skill never names it.
- From: `SKILL.md:28`, `flow_runner.py:457` (`next_question`); the check exists only in `nudge` at `flow_runner.py:754`.

### 2. Plain talk is saved as an answer (7 of 7, severity 3)
- Turn: Sam 16.
- Person: "Can we stop for a minute." / "Too many prompts... stop asking me things." / "Actually wait... Change that." System: "Answer candidate routed for normal logging."
- Also "Uh... can you repeat that?", "Why do you need this?", "skip that one", and questions back. Only exact short phrases are understood; everything else falls to `default_answer`.
- From: `meta_router.py:303-345` (the exact-phrase map and the fallback).

### 3. Silence gets the same hard question again, then blames the speaker (7 of 7, severity 3)
- Turn: Sam 10.
- System repeats "What is the truth that would be unbearable to admit...?" three times, then "I could not confirm that my last message reached you... Check the speaker or the text channel". Person: "I heard you. I heard you the first time. Stop. Skip it."
- The skill says to run `watchdog.py tick` and speak each `send`, and never says to confirm delivery, so silence is read as a failed send. A voice host that confirms delivery may not see this; a text host following the skill does.
- From: `SKILL.md:46`, `watchdog.py:67` and `watchdog.py:93`.

### 4. One unanswered question blocks the rest of the day (7 of 7, severity 3)
- Turn: Priya 36, at 19:30.
- System: "REFUSED: out of order in daytime. Next is D1700 day_1700, got day_1930... never skip or invent." Person: "Is that the old one? I can't. Skip it."
- `--next` ignores the clock. It offers 11:00 right after the morning, still shows 15:15 at 17:00, and at 20:45 gives the 21:00 question instead of the night plan. The night plan needs `--phase`, which the skill never names.
- Devon, up at 02:40, got the next day's morning excavation in place of the unfinished evening.
- From: `flow_runner.py:457` and `flow_runner.py:497-505` (order refusal), `SKILL.md:28`, `SKILL.md:34`.

### 5. Things get filed as commitments without a yes, and twice over (7 of 7, severity 3)
- Turn: Sam 50.
- The skill says "Without a yes, nothing is filed." Logging the night plan and evening actions filed 5 new items with no ask. One plan for Jo became 3 items; "if I choose to" became a task. Priya got "Report." and "Open the report first." Elena got "Maybe answer the print shop."
- A changed plan cannot replace the old item; the old one stays open (Alex, Marcus).
- From: `flow_runner.py:612-622` and `:715` call `commitment_ledger.extract` (`commitment_ledger.py:376`) on every log; `SKILL.md:33` says the opposite.

### 6. Builder notes are read out loud to the person (7 of 7, severity 2 to 3)
- Turn: Elena 40.
- "Where does each non-negotiable go in tomorrow's blocks? (Muse proposes; Oliver confirms by voice)". Also "(Fiore Unschedule)".
- Nothing then proposes any blocks. "You pick" is saved as the answer.
- From: `ssot/registry.json:352` (and NB4 below it), made literal by the word-for-word rule in `SKILL.md`.

### 7. A season reset on day one says "90-day season complete!" (7 of 7, severity 1 to 2)
- "You stamped 0.2 quality hours and banked 1 hours of guilt-free play." Planned play is counted as done.
- From: the reset line in `ssot/config.example.json:842`, filled at `unschedule.py:704`.

### 8. Nobody can write the season file without reading the code (6 of 7, severity 2 to 3)
- "REFUSED: season_label: Field required." One missing field per try; up to five refusals. A lunch or a meeting inside work hours is refused as an overlap, and Priya's one team call was dropped to get a save.
- From: `docs/unschedule.md:25` (no format shown), `unschedule.py:344`, `ssot/models.py:538-575`.

### 9. Commands written in the skill fail as written (6 of 7, severity 1 to 2)
- `micro_sequence.py evaluate` and `task_types.py pattern` exit 2 without `--date` and `--question-key`. `--next` never prints the `spoken_lead_in` the skill says to speak.
- From: `SKILL.md:54`, `SKILL.md:55`, `SKILL.md:29`.

### 10. Stuck and shame lines get nothing, or the wrong help (6 of 7, severity 2 to 3)
- "I completely ruined this week" returned no trigger (Marcus). Elena's stuck sentence returned none. Crying over an end-of-life question got a task-starting step (Chloe). End-of-day lines were offered at 15:15 (Priya).
- From: `micro_sequence.py:155-164`, the playbook offers in `ssot/config.example.json`.

### 11. The first morning is too long (5 of 7, severity 3)
- 13 deep questions, several with up to six parts, after 4 onboarding questions, before work. No count, no end in sight. Elena, asked the ten-year question: "I feel completely blank right now... my brain just won't move."
- From: `ssot/registry.json:56` onward; `SKILL.md:34`.

### 12. A correction says "amended" and changes nothing (3 of 7, severity 3, data wrong)
- Alex 22: `"ok": true, "amended": "M02 pain_complaints slot=complaints"`. The old words stayed.
- A part-level fix on an already logged answer points at an older block, and the reader drops it as superseded.
- From: `repair_amend.py:345-348` (`continue`), success printed at `repair_amend.py:679`.
- Related (Chloe, Elena): search returns the old words, or misses the new ones (`store.py:397`).

### Smaller ones
- Low and Minimum mode are promised and then nothing gets shorter (Chloe, Elena, Priya): `SKILL.md:52`.
- A new user is never sent to onboarding; `--next` goes straight to the morning: `SKILL.md:45`. Also seen on a clean copy.
- The check-in clock ignores the sleep block the person just gave (Devon sleeps 04:00 to 12:00 and is asked at 11:00).
- A skip on a half-answered question hides the parts already given (Priya, Devon): `flow_runner.py:727`.
- The day ends with no "what happens next" (Priya, Sam).

## What this run cannot tell you

- These are model guesses, not people. Nothing here measures a real audience.
- One session played both the person and the assistant for each profile. It answered the day in one sitting first, but a live model may follow the skill less exactly.
- Text only. No audio, so voice pauses, speech latency and barge-in were not tested.
- Clock times were set with `--actual-at`; the silence timer ran on the real clock with short waits.
- No no-read control reader: there is no quiz here, so the control rule does not apply. No delayed-memory round.
- The throwaway copy used the example config, so commitments were filed under "Alex". Onboarding never asks a name, but on a set-up install the name would be the person's own. It is left out of the ranking.
- Quote check: 129 of 130 quoted system lines were found in the transcripts or product files. The one miss is a paraphrase of `SKILL.md:55` (Elena).
- Fixed wording was kept, so no rewording was tried.

## Evidence

- [findings.json](findings.json): every sticking point from every run, with the turn, both sides' words and the line.
- [turns/](turns/): one file per profile, one line per turn that reached the person.
- Raw command logs are not published.
