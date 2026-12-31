# Task-type avoidance tracking

**What this is:** the owner's NotebookLM ADHD research, copied word for word.
**Why it exists:** it is the evidence behind `flow/task_types.py`.
**Benefits:** the reasoning stays with the code, with nothing summarized or softened.
**How to use it:** read it for the why. Sample code in it is reference only; where it differs from [the decisions](../../arc42/decisions.md), the decision wins.
**One next step:** compare a change to `flow/task_types.py` with [the decisions](../../arc42/decisions.md).

## Attribution

<!-- fill {{part:credit-adapts}} -->
This project adapts Dan Koe's "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda's [breakdown](https://www.instagram.com/share/BAgcXOvWs7).
<!-- /fill -->

Source: ticket COA-1427, attached document "Task-type avoidance tracking (Oliver's NotebookLM ADHD corpus)", 2026-12-27. Everything below the line is the document as attached; only ticket links are written as plain ids.

---

Source: Oliver's NotebookLM ADHD corpus, pasted by Oliver 2026-12-27 22:29Z. Two parts, verbatim. Where it differs from Oliver's fixed decisions (six check-ins, COA-1421 ledger rules, no reward tokens), COA-1427 says which wins.

---

## Part 1

# Task-Type Avoidance Tracking Engine: "Get What You Want"

This specification details the task-type avoidance tracking architecture for **"Get What You Want"**, an open-source, voice-first daily identity system for ADHD and AuDHD adults.

Operating strictly within the system's fixed constraints—six check-in windows per day, zero overdue debt counters or streak-loss warnings, a 2-minute micro-action fallback for dropped commitments, and deterministic state machine logging with explicit user confirmation—this feature transforms task avoidance from a source of shame into actionable operational intelligence.

---

### a. Research-Backed Taxonomy of Aversive Task Types

Based on the neurobiological and behavioral literature in the notebook, executive dysfunction in ADHD and AuDHD is not driven by generic importance, but by specific neurocognitive barriers that heighten limbic friction. Tasks are categorized into seven aversive types:

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    RESEARCH-BACKED AVERSIVE TASK TAXONOMY                       │
├─────────────────────┬─────────────────────────────────┬─────────────────────────┤
│ TASK TYPE ID        │ NEUROBIOLOGICAL BARRIER         │ CORE AVERSIVE TRIGGER   │
├─────────────────────┼─────────────────────────────────┼─────────────────────────┤
│ 1. yellow_admin     │ Low-Stimulation / High Effort   │ Monotonous paperwork,   │
│                     │ (Yellow Quadrant "Kryptonite")  │ taxes, expense reports  │
├─────────────────────┼─────────────────────────────────┼─────────────────────────┤
│ 2. monster_ambiguous│ High Predicted Metabolic Cost   │ Vague starting line,    │
│                     │ & Working Memory Overload       │ multi-step scope        │
├─────────────────────┼─────────────────────────────────┼─────────────────────────┤
│ 3. rsd_social_exposure│ Emotional Threat / Fear of      │ Phone calls, pitch      │
│                     │ Criticism or Rejection (RSD)    │ emails, asking for help │
├─────────────────────┼─────────────────────────────────┼─────────────────────────┤
│ 4. perfectionist_threat│ Fear of Failure / All-or-Nothing│ High stakes, outcome    │
│                     │ Self-Judgment                   │ anxiety, high standards │
├─────────────────────┼─────────────────────────────────┼─────────────────────────┤
│ 5. novelty_decay    │ Novelty-to-Tedium Pipeline      │ Routine maintenance,    │
│                     │ (Attenuated Tonic Dopamine)     │ habituated chores       │
├─────────────────────┼─────────────────────────────────┼─────────────────────────┤
│ 6. friction_transition│ High Set-Shifting Switching    │ Shifting focus across   │
│                     │ Costs & Autistic Inertia        │ different contexts      │
├─────────────────────┼─────────────────────────────────┼─────────────────────────┤
│ 7. waiting_dependency│ Loss of Autonomy & Urgency      │ External bottlenecks,   │
│                     │ Disconnect                      │ blocked steps           │
└─────────────────────┴─────────────────────────────────┴─────────────────────────┘
```

1. `yellow_admin` **(Low Stimulation / High-Effort Admin):** Low-dopamine "kryptonite" tasks (filing expense reports, paperwork, paying bills, routine forms) that offer near-zero immediate stimulation while requiring sustained executive focus.
2. `monster_ambiguous` **(Unclear First Step / Multi-Step Scope):** Large, undefined projects (*"Write report"*, *"Clean house"*) that trigger the basal ganglia's "No-Go" pathway by over-estimating metabolic energy cost and overloading working memory RAM.
3. `rsd_social_exposure` **(Social Exposure / Risk of Judgment):** Tasks involving direct interpersonal vulnerability, phone calls, sales pitches, or requesting feedback, which trigger Rejection Sensitive Dysphoria (RSD) and severe emotional pain.
4. `perfectionist_threat` **(Emotionally Loaded / Fear of Failure):** High-stakes deliverables where intense self-criticism and "all-or-nothing" perfectionism cause emotional avoidance to disarm the threat of falling short.
5. `novelty_decay` **(Monotonous Routine / Novelty Decay):** Tasks that were exciting during onboarding but have decayed into tedium due to habituation in mesoaccumbens dopamine pathways.
6. `friction_transition` **(Complex Set-Shifting / High Transition Cost):** Tasks requiring context switching across disparate tools or environments, which trigger autistic inertia and high switching costs.
7. `waiting_dependency` **(Interpersonal Dependency / Waiting on Others):** Tasks where progress is blocked by external input, destroying artificial urgency and causing complete loss of momentum.

---

### b. Reliable Task-Type Assignment Protocol

To assign task types without adding setup friction or cognitive load:

1. **Deterministic Keyword Matcher (Fast-Path):** When a commitment is created, the system scans the text against static keyword arrays (e.g., `["email", "call", "zoom"]` (\\rightarrow) `rsd_social_exposure`; `["tax", "form", "bill", "expense"]` (\\rightarrow) `yellow_admin`; `["plan", "project", "clean", "build"]` (\\rightarrow) `monster_ambiguous`).
2. **LLM Suggestion + 1-Tap Confirmation:** The model proposes a type in plain words during the assent loop (*"Sounds like a phone task. Tag it as Social Exposure?"*).
3. **1-Word Voice/Tap Selection (Fallback):** If keywords yield zero matches and the model confidence is below (0.75), the system offers a 1-tap option on screen or accepts a single spoken word (*"Admin"*, *"Big Task"*, *"Social"*).
4. **Mandatory Explicit Assent:** No tag is saved to the ledger without an explicit "yes" or button tap.

---

### c. Pattern Detection Threshold

A task-avoidance pattern is detected when an individual drops commitments of the **same task type 3 times within a rolling 14-day telemetry audit**.

```
                     [ 14-DAY ROLLING TELEMETRY AUDIT ]
                                     │
          ┌──────────────────────────┴──────────────────────────┐
          ▼                                                     ▼
[ Type Drops < 3 ]                                    [ Type Drops ≥ 3 ]
  Keep quiet; offer standard 2-minute                 Trigger Pattern State &
  micro-action fallback                      Schedule Curiosity Question
```

* **Rationale:** A single dropped commitment is normal daily variance; two drops represent mild friction. A third drop within 14 days signals systemic executive friction requiring intervention.
* **Zero Debt Accumulation:** Unworked tasks expire silently after 48 hours. The 3-drop threshold tracks *patterns across time*, not accumulated backlog debt.

---

### d. Curiosity Question Wording & Cadence Rules

#### Wording Style (Declarative & Non-Judging)

The curiosity question must adhere strictly to the **Producer Self-Talk Lexicon**. It must never use moralizing, evaluative, or coercive words (*should, must, why didn't you, fail, late, overdue*).

* **Allowed Phrasing:** *"I noticed \[Task Type\] items have felt heavy this week. What's making this kind of move take extra energy right now?"*
* **Forbidden Phrasing:** *"Why do you keep procrastinating on your admin tasks?"* (Triggers RSD and shame spirals).

#### Cadence Rules (Nagging Protection)

1. **Maximum Frequency:** At most **one curiosity question every 7 days** across the entire system.
2. **Check-in Only:** Asked *only* during the morning launch or evening check-in turns—never as an unprompted push notification.
3. **1-Tap Pass Option:** Always accompanied by a clear exit option (*"Skip for now"*). If unacknowledged or declined, the system drops the topic immediately and remains silent.

---

### e. Matching Strategies per Task Type

When the user confirms the heavy task type, the system matches it to an evidence-backed intervention from the playbook:

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                       INTERVENTION MATCHING MATRIX                              │
├───────────────────────┬─────────────────────────────────┬───────────────────────┤
│ TASK TYPE             │ MATCHED EVIDENCE-BASED STRATEGY │ MECHANISM OF ACTION   │
├───────────────────────┼─────────────────────────────────┼───────────────────────┤
│ 1. yellow_admin       │ Body Doubling OR                │ Social facilitation;  │
│                       │ Auditory Layering (Sides)       │ Stochastic resonance  │
├───────────────────────┼─────────────────────────────────┼───────────────────────┤
│ 2. monster_ambiguous  │ Micro-Sequencing                │ Basal ganglia D1/D2   │
│                       │ (The Goblin Protocol)           │ cost recalibration    │
├───────────────────────┼─────────────────────────────────┼───────────────────────┤
│ 3. rsd_social_exposure│ Vent Vault 24h Buffer OR        │ External inhibition   │
│                       │ Co-Pilot Scripting              │ control ("brain brake")│
├───────────────────────┼─────────────────────────────────┼───────────────────────┤
│ 4. perfectionist_threat│ "Ugly First Draft" Method       │ Emotional reframing;  │
│                       │                                 │ lowers stakes         │
├───────────────────────┼─────────────────────────────────┼───────────────────────┤
│ 5. novelty_decay      │ Dopamine Roulette OR            │ Variable Ratio        │
│                       │ Controlled Prompt Rotation      │ Reinforcement (RPE)   │
├───────────────────────┼─────────────────────────────────┼───────────────────────┤
│ 6. friction_transition│ 50% Transition Buffer           │ Prevents autistic     │
│                       │ + 1-Item Focus Card             │ transition shock      │
├───────────────────────┼─────────────────────────────────┼───────────────────────┤
│ 7. waiting_dependency │ Strategic Vault Parking         │ Removes debt memory;  │
│                       │                                 │ protects baseline RAM │
└───────────────────────┴─────────────────────────────────┴───────────────────────┘
```

1. `yellow_admin` **(\\rightarrow) Virtual Body Doubling or Auditory Layering (Sides):** Working alongside a virtual co-pilot or adding brown noise/lo-fi beats supplies social containment and stochastic resonance to make low-stimulation work tolerable.
2. `monster_ambiguous` **(\\rightarrow) Micro-Sequencing (Goblin Protocol):** Deconstructs the vague goal into a binary 2-minute physical movement (*"Open laptop lid"*), shrinking predicted effort to near zero.
3. `rsd_social_exposure` **(\\rightarrow) Vent Vault 24-Hour Buffer:** Catches high-emotion or high-anxiety drafts and holds them for a 24-hour cool-off period, acting as an external inhibition control prosthetic.
4. `perfectionist_threat` **(\\rightarrow) "Ugly First Draft" Method:** Gives explicit permission to execute a task poorly at first, lowering emotional stakes and neutralizing fear of failure.
5. `novelty_decay` **(\\rightarrow) Dopamine Roulette (Task Randomization):** Uses variable ratio reinforcement (loot box mechanics) to randomize the entry point, firing a dopamine spike before starting.
6. `friction_transition` **(\\rightarrow) 50% Transition Buffers:** Inserts a 10-minute visual downshift timer before task switching to eliminate transition shock.
7. `waiting_dependency` **(\\rightarrow) Strategic Vault Parking:** Moves blocked items to an "Intentionally Parked" state, removing them from active focus views without generating failure labels.

---

### f. Link to Emotional Regulation, RSD, & Clinical Safety Routing

#### Rejection Sensitive Dysphoria (RSD) Mechanics

Up to 99% of ADHD adults experience RSD—an acute, visceral emotional reaction to perceived rejection, criticism, or failure. Social rejection activates the dorsal Anterior Cingulate Cortex (dACC) and anterior insula, firing the exact neural circuits that process physical, somatosensory pain (*"a punch to the chest"*). When a system displays red warning badges or overdue task counters, it triggers an RSD emotional crash, causing the user to abandon the tool to escape shame.

```
Red Badges / Overdue Alarms ──► dACC/Insula Pain Signal ──► Amygdala Hijack ──► Tool Abandonment
```

#### Mitigating the Abstinence Violation Effect (AVE)

To prevent the Abstinence Violation Effect (where a minor lapse is viewed as total failure):

* **Neutral Badge Colors:** Replace saturated red error banners with Slate Grey (`Pending Audit`) or Soft Amber (`Next Move Ready`).
* **Silent Task Expiration:** Unworked commitment slots expire quietly after 48 hours without accumulating negative debt counters.
* **Clean Slate Re-Entry:** When returning after a gap, the system states: *"System was on standby. Zero debt accumulated. Ready for today's clean slate?"*.

#### Clinical Safety Boundaries & Outside Support Routing

Because 85% of autistic adults and a majority of ADHD adults experience alexithymia (impaired interoceptive awareness of fatigue/stress), the model must monitor for profound burnout or crisis cues:

```
[ CONVERSATIONAL DIALECTIC AUDIT ]
                 │
                 ├── Low Dopamine / Task Avoidance ──► Deploy Playbook Interventions
                 │
                 └── Crisis / Burnout Cues ─────────► HALT PRODUCTIVITY COACHING
                     (Self-harm, profound despair,   ──► Deploy Crisis Safety Net Script
                      dorsal vagal freeze)           ──► Route to 988 / Crisis Resources
```

* **Safety Routing Cues:** Explicit expressions of worthlessness, suicidal ideation, or persistent dorsal vagal numbness (*"I can't function anymore"*, *"I want to disappear"*).
* **Mandatory Safety Action:** The agent **halts all productivity coaching immediately**, suppresses all action prompts, and outputs national crisis resources (988 Lifeline / Crisis Text Line).

---

### Data Schema Amendments

Add the following fields to `ssot/registry.json` and `state.py`:

```json
{
  "task_avoidance_schema": {
    "commitment_id": "cmt_89f2a1b0",
    "task_type": "yellow_admin",
    "task_type_confidence": 0.92,
    "assignment_method": "KEYWORD_MATCH",
    "user_confirmed_tag": true,
    "drop_count_rolling_14d": 3,
    "avoidance_pattern_detected": true,
    "curiosity_question_last_asked": "2026-12-20T08:30:00Z",
    "matched_intervention_id": "body_doubling",
    "clean_slate_reset_count": 1
  }
}
```

---

### State Machine Transitions

```
[ COMMITTED ]
      │
      ├─► (Completed 30-min Block) ──► [ GOLD_BLOCK_STAMPED ] (Pay 50% PX reward)
      │
      └─► (Slot Unworked / Dropped) ──► [ DROPPED_COMMITMENT ]
                                             │
                                             ▼
                               [ OFFER 2-MIN MICRO-ACTION ] (Pay 50% PX on start)
                                             │
                                             ├─► (User Accepts) ──► [ HONEST_START_WIN ]
                                             │
                                             └─► (User Declines / Expires 48h)
                                                       │
                                                       ▼
                                         [ 14-DAY TELEMETRY AUDIT ]
                                                       │
                                     ┌─────────────────┴─────────────────┐
                                     ▼                                   ▼
                           [ Type Drops < 3 ]                  [ Type Drops ≥ 3 ]
                           Clean Slate Standby           PATTERN_DETECTED
                                                                         │
                                                                         ▼
                                                           [ CURIOSITY_QUESTION ]
                                                           (Max 1 per 7 days)
                                                                         │
                                                                         ▼
                                                           [ INTERVENTION_MATCHED ]
```

---

### Example Spoken Lines (Warm, Plain, Non-Coercive)

1. **Tag Assignment Assent:**

   > *"Sounds like updating that spreadsheet is an admin task. Want me to tag it as Yellow Admin?"*
2. **2-Minute Micro-Action Offer (On Dropped Commitment):**

   > *"No problem at all on dropping that session. Want to try a 2-minute micro-start—just open the file and type one word? That counts as a full win."*
3. **Pattern Curiosity Question (Non-Judging):**

   > *"I noticed admin tasks have taken extra energy this week. What's making this kind of move feel heavy right now?"*
4. **Intervention Offer (Matched Strategy):**

   > *"Got it. Ambiguous steps carry a high activation cost. Want me to run the Goblin Protocol and break this into a 2-minute physical step?"*
5. **Zero-Pressure Exit (User Declines Everything):**

   > *"Zero problem. The system is on standby—no debt lost. Your clean slate is ready whenever you are."*

---

### Strength of Evidence Summary Matrix

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    STRENGTH OF EVIDENCE MATRIX                                  │
├───────────────────────────────┬─────────────────┬───────────────────────────────┤
│ RECOMMENDATION / FEATURE      │ EVIDENCE TIER   │ KEY SOURCE CITATIONS          │
├───────────────────────────────┼─────────────────┼───────────────────────────────┤
│ 1. 2-Minute Micro-Action      │ Tier 1 (RCT /   │ Solanto et al. (2010);        │
│    Initiation Fallback        │ CBT Monograph)  │ Micro-Sequencer Protocols │
├───────────────────────────────┼─────────────────┼───────────────────────────────┤
│ 2. Zero-Debt Relapse          │ Tier 1 (Clinical│ Marlatt & Gordon (1985);      │
│    Forgiveness & AVE          │ Psychology)     │ Sirois (2013, 2024) │
├───────────────────────────────┼─────────────────┼───────────────────────────────┤
│ 3. RSD Fire-Break /           │ Tier 1 (fMRI /  │ Dodson (2021); Eisenberger    │
│    Vent Vault Intercept       │ Neuroimaging)   │ et al. (2003)   │
├───────────────────────────────┼─────────────────┼───────────────────────────────┤
│ 4. Producer Self-Talk Lexicon │ Tier 1 (CBT /   │ Solanto et al. (2010); Fiore  │
│    (Ban coercive terms)       │ ACT Models)     │ (1988); pdanorthamerica │
├───────────────────────────────┼─────────────────┼───────────────────────────────┤
│ 5. Virtual Body Doubling &    │ Tier 1 (RCT /   │ Badgaiyan (2015); Sikström    │
│    Auditory Layering          │ Electrophys)    │ & Söderlund (2007)│
├───────────────────────────────┼─────────────────┼───────────────────────────────┤
│ 6. 14-Day 3-Drop Threshold    │ Tier 4 (Owner   │ Telemetry Audits;             │
│    & 7-Day Curiosity Cadence  │ Heuristic)      │ W3C COGA Guidelines│
└───────────────────────────────┴─────────────────┴───────────────────────────────┘
```

---

### Top 5 Design Rules Ranked by Long-Term Follow-Through

#### 1. Eliminate the Abstinence Violation Effect (AVE) & Shame Counters

* **Rule:** Never display streak-loss warnings (`0 Days`), missed task lists, or red error badges.
* **Why it Ranks #1:** Viewing an accumulated "debt list" triggers RSD emotional pain and shame spirals, causing 90%+ of neurodivergent users to permanently abandon productivity tools to escape distress.

#### 2. Schedule Guilt-Free Play First (The Unschedule Core)

* **Rule:** Block non-negotiable sleep, meals, and guilt-free leisure *before* accepting any project work.
* **Why it Ranks #2:** Guilt-free play preserves baseline tonic dopamine and dismantles the "deprivation mindset," preventing the "Red-Blue Slide" from panic-work directly into zombie doomscrolling.

#### 3. Default to 2-Minute Micro-Actions & "Honest Starts"

* **Rule:** Shrink all initiation fallbacks to binary physical steps requiring zero cognitive load (*"Touch one dish"*, *"Open laptop lid"*).
* **Why it Ranks #3:** High predicted metabolic effort locks the basal ganglia's "No-Go" pathway. Micro-actions reduce activation energy to near zero, firing the D1 "Go" signal.

#### 4. Mandate the Producer Self-Talk Lexicon

* **Rule:** Strictly ban coercive, moralizing words (*should, must, overdue, late, failed*) in favor of declarative choice language (*"I choose to start"*, *"system on standby"*).
* **Why it Ranks #4:** Imperative commands trigger autonomic threat responses in Pathological Demand Avoidance (PDA) and RSD profiles, causing instant defiance or freeze.

#### 5. Enforce Ambient, Non-Nagging Point-of-Performance Interaction

* **Rule:** Cap proactive pushes to 3 predictable daily windows; respect "not yet" without repeating alarms; require 1-tap assent before logging.
* **Why it Ranks #5:** Impaired sensory gating causes rapid notification fatigue. Non-intrusive, predictable interactions protect executive bandwidth and sustain engagement across multi-month horizons.

---

## Part 2

### 1. The Task-Type Assignment Protocol

To tag commitments accurately without introducing setup fatigue or cognitive friction, **Get What You Want** uses a three-tier, zero-friction assignment protocol. The ADHD brain is easily depleted by pre-work steps and administrative micro-tasks. Therefore, assignment is automated using passive text matching, validated conversationally, and logged **only after explicit user confirmation**.

```
                          [ COMMITMENT CREATED ]
                                    │
                                    ▼
                     [ 1. Fast-Path Keyword Engine ]
                                    │
          ┌─────────────────────────┴─────────────────────────┐
          ▼                                                   ▼
[ Confidence ≥ 0.75 ]                               [ Confidence < 0.75 ]
Suggest tag during Assent Loop                      Offer 1-Word Voice/Tap
("Tag as Social Exposure?")                         ("Admin, Big Task, Social?")
          │                                                   │
          └─────────────────────────┬─────────────────────────┘
                                    │
                                    ▼
                     [ 2. Explicit User Assent ]
                    (Must say "Yes" / Tap button)
                                    │
                                    ▼
                     [ 3. Deterministic Log Entry ]
```

---

#### Step 1: Fast-Path Keyword Engine

When a user dictates a commitment, the state machine scans the text against static keyword arrays mapped to the seven aversive task types:

* `yellow_admin` **(Low Stimulation / High-Effort Admin):**
  `["tax", "form", "bill", "expense", "filing", "paperwork", "invoice", "spreadsheet", "receipt", "audit"]`
  *Neurobiological Friction:* Low-dopamine "kryptonite" tasks requiring sustained executive effort for zero immediate dopamine reward.
* `monster_ambiguous` **(Unclear First Step / Multi-Step Scope):**
  `["plan", "project", "clean", "build", "write report", "organize", "redesign", "develop", "figure out", "setup"]`
  *Neurobiological Friction:* High predicted metabolic cost in the basal ganglia, triggering "No-Go" inhibition loops and working memory overload.
* `rsd_social_exposure` **(Social Exposure / Risk of Judgment):**
  `["email", "call", "zoom", "pitch", "feedback", "ask", "follow-up", "negotiate", "text back", "reach out"]`
  *Neurobiological Friction:* Emotional threat signaling that activates physical pain pathways (dACC/insula) due to Rejection Sensitive Dysphoria (RSD).
* `perfectionist_threat` **(Emotionally Loaded / Fear of Failure):**
  `["presentation", "launch", "final draft", "review", "portfolio", "submission", "exam", "article", "speech"]`
  *Neurobiological Friction:* High-stakes outcome anxiety leading to all-or-nothing emotional avoidance.
* `novelty_decay` **(Monotonous Routine / Novelty Decay):**
  `["daily routine", "maintenance", "chores", "recurring", "laundry", "dishes", "weekly review", "cleanup"]`
  *Neurobiological Friction:* Habituation of mesoaccumbens dopamine release as initial novelty fades into tedium.
* `friction_transition` **(Complex Set-Shifting / Context Switching):**
  `["switch", "context", "migrate", "reconfigure", "re-organize", "transfer", "install", "format"]`
  *Neurobiological Friction:* High cognitive set-shifting costs and autistic inertia when transitioning between disparate mental tasks.
* `waiting_dependency` **(Interpersonal Dependency / Waiting on Others):**
  `["waiting on", "approval", "blocked by", "pending reply", "expecting", "sign-off", "dependency"]`
  *Neurobiological Friction:* Loss of artificial urgency and momentum when external bottlenecks halt progress.

---

#### Step 2: Declarative Assent Loop (LLM Voice Layer)

If the keyword engine matches a category with confidence (\\ge 0.75), the model incorporates the suggested tag into its standard commitment assent loop using **declarative, non-coercive microcopy**:

* **Spoken Script:** *"Sounds like sending that proposal has some social exposure attached. Tag it under Social Exposure?"*
* **Autonomy Rule:** The model never asserts a tag as a rigid diagnosis. It frames the tag as an operational tool to help the system lower activation energy later.

---

#### Step 3: 1-Word Voice/Tap Selection (Fallback Path)

If keyword confidence falls below (0.75), the system refrains from guessing. It surfaces three high-contrast inline buttons on screen or accepts a single spoken word:

* **Spoken Prompt:** *"How does this task feel—Admin, Big Task, or Social?"*
* **1-Tap Interface:** Displays `[ 📄 Admin ]`, `[ 🧱 Big Task ]`, `[ 💬 Social ]` in the mobile thumb zone.

---

### 2. Exact Data Fields for Avoidance Tracking Schema

The tracking schema is embedded directly within the state machine's local JSON database (`ssot/registry.json` or Pydantic `state.py` models). It records pattern telemetry while guaranteeing **zero debt accumulation, zero public shame counters, and zero streak resets**.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "TaskAvoidanceTrackingSchema",
  "description": "ADHD-optimized telemetry schema for non-shaming pattern detection.",
  "type": "object",
  "required": [
    "commitment_id",
    "task_type",
    "task_type_confidence",
    "assignment_method",
    "user_confirmed_tag",
    "drop_count_rolling_14d",
    "avoidance_pattern_detected",
    "clean_slate_reset_count"
  ],
  "properties": {
    "commitment_id": {
      "type": "string",
      "format": "uuid",
      "description": "Unique identifier for the action commitment slot."
    },
    "task_type": {
      "type": "string",
      "enum": [
        "yellow_admin",
        "monster_ambiguous",
        "rsd_social_exposure",
        "perfectionist_threat",
        "novelty_decay",
        "friction_transition",
        "waiting_dependency"
      ],
      "description": "The research-backed aversive task category assigned to this commitment."
    },
    "task_type_confidence": {
      "type": "number",
      "minimum": 0.0,
      "maximum": 1.0,
      "description": "Confidence score generated by the keyword matcher or LLM suggestion engine."
    },
    "assignment_method": {
      "type": "string",
      "enum": ["KEYWORD_MATCH", "LLM_ASSENT", "ONE_WORD_FALLBACK"],
      "description": "The exact protocol path used to categorize the commitment."
    },
    "user_confirmed_tag": {
      "type": "boolean",
      "description": "Must be true. Asserts that the user explicitly confirmed the tag before logging."
    },
    "drop_count_rolling_14d": {
      "type": "integer",
      "minimum": 0,
      "description": "Number of times tasks matching this specific task_type were dropped across a rolling 14-day window."
    },
    "avoidance_pattern_detected": {
      "type": "boolean",
      "description": "Triggers true when drop_count_rolling_14d >= 3. Signals eligibility for a curiosity question."
    },
    "curiosity_question_last_asked": {
      "type": ["string", "null"],
      "format": "date-time",
      "description": "Timestamp of the last curiosity question asked for this task_type (enforces max 1 ask per 7 days)."
    },
    "matched_intervention_id": {
      "type": ["string", "null"],
      "enum": [
        "body_doubling",
        "micro_sequencing",
        "vent_vault",
        "ugly_draft",
        "dopamine_roulette",
        "transition_buffer",
        "vault_parking",
        "none"
      ],
      "description": "The specific evidence-based strategy paired with this task type upon pattern detection."
    },
    "clean_slate_reset_count": {
      "type": "integer",
      "minimum": 0,
      "description": "Total number of clean-slate re-entries applied to this category, preserving zero-debt execution history."
    }
  }
}
```

---

### Key Operational Rules for this Schema

1. **Passive Telemetry Audit:** The `drop_count_rolling_14d` updates silently in the background when a commitment slot expires or is stepped down to a micro-action. It **never displays as a public red badge** or "failed" label on the user's dashboard.
2. **The 7-Day Curiosity Cadence:** The `curiosity_question_last_asked` timestamp ensures the system poses at most **one curious question every 7 days** across all task types, preventing notification fatigue and nagging dynamics.
3. **Clean Slate Guarantee:** Applying a clean-slate re-entry resets active drop counters while incrementing `clean_slate_reset_count`. Past unworked tasks expire cleanly into the Vault without carrying time debt forward.

🧠 **Next Steps:** Would you like to generate the complete Pydantic models for this schema in `state.py`, or draft the exact Python flow-runner handlers for triggering the pattern-detection curiosity loops?
