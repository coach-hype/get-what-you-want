# Low-dopamine playbook

**What this is:** the owner's research playbook for noticing a low-dopamine state and offering one fitting intervention.
**Why it exists:** the state machine owns the daily check-ins, while the host model needs a small, evidence-based reference when a person is stuck or low.
**Benefits:** one place holds the states, interventions, offering rules, and banned words word for word, so code can hand the model one block at a time.
**How to use it:** read `python3 flow/playbook.py block --state STATE_ID` for one state's block and its fitting interventions; when a crisis phrase appears, stop coaching and follow "Crisis comes first" in `SKILL.md`. The crisis script in the text below is no longer used: the person's own AI answers.
**One next step:** run `python3 flow/playbook.py check` after any edit to the SSOT.

## Attribution

The text below is the owner's research, copied word for word, as the Low-Dopamine Intervention Playbook for "Get What You Want". The wider repository is inspired by Dan Koe's <!-- fill [original X post]({{launch.x_post_url}}) -->[original X post](https://x.com/thedankoe/status/2010751592346030461)<!-- /fill -->, via <!-- fill [Ariana Pineda's Instagram breakdown]({{launch.breakdown_url}}) -->[Ariana Pineda's Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7)<!-- /fill -->.
---
# Low-Dopamine Intervention Playbook: "Get What You Want"

This playbook serves as a structured reference file for the conversational AI agent in **"Get What You Want"**. Operating within a voice-first architecture governed by a 6-check-in state machine, the language model detects neurocognitive friction states, selects an evidence-based intervention, and presents it as a low-arousal, non-coercive invitation.

---

## Part 1: Detection Framework

The agent continuously evaluates speech transcripts, response latencies, and behavioral cues during each of the six daily check-in turns to map the user's current state.

```
[ DETECT VOICE & BEHAVIORAL CUES ]
                 │
                 ▼
[ MAP TO NEUROCOGNITIVE STATE ]
                 │
                 ▼
[ CONFIDENCE CHECK (High vs. Low) ]
 ├── High (≥ 0.80) ──► Present Targeted 1-Tap / Spoken Offer
 └── Low (< 0.80)  ──► Ask 1 Gentle Diagnostic Clarification Question
```

### State Blocks

```yaml
state_id: cant_start
state_name: Task Paralysis / Initiation Deficit
neurobiological_mechanism: >
  Low baseline tonic dopamine in the striatum causes the basal ganglia's "No-Go" pathway 
  to dominate, overestimating the metabolic cost of starting a task.
typical_phrases:
  - "I'm stuck."
  - "I can't make myself do this."
  - "I've been staring at my laptop for an hour."
  - "I know what I need to do, but I'm frozen."
voice_and_behavioral_cues:
  - Long response latency before speaking (> 3000 ms pause).
  - Heavy sighing, flat vocal affect, or fragmented sentences.
  - Repeatedly selecting "not yet" or leaving prompts open.
  - Time of day: Morning launch window or after a context shift.
confidence_threshold: 0.80
gentle_clarification_question: >
  "Does the starting line feel too far away, or are you just running low on physical gas?"
```

```yaml
state_id: bored_understimulated
state_name: Under-stimulation / Tedium
neurobiological_mechanism: >
  Attenuated tonic dopamine creates a hypo-dopaminergic baseline ("the hum"), 
  making low-stimulation tasks (Yellow Quadrant admin) feel physically painful.
typical_phrases:
  - "This is so boring."
  - "I've been scrolling social media for 45 minutes."
  - "I can't focus on this paperwork."
  - "What's the point of doing this right now?"
voice_and_behavioral_cues:
  - Rapid, distracted vocal pace or restless fidgeting sound.
  - Distracted tangents; mentioning phone app usage.
  - Mid-afternoon circadian lull (14:00–15:30).
confidence_threshold: 0.75
gentle_clarification_question: >
  "Is your brain looking for a spark of excitement to get moving, or are you trying to escape a boring task?"
```

```yaml
state_id: overwhelmed
state_name: Sympathetic Overdrive / Excessive Executive Load
neurobiological_mechanism: >
  Cognitive load exceeds prefrontal working memory capacity; amygdala hyper-arousal 
  triggers an acute "freeze" or "fight-or-flight" sympathetic surge.
typical_phrases:
  - "There is too much to do."
  - "My brain has too many tabs open."
  - "I don't even know where to begin."
  - "Everything is urgent right now."
voice_and_behavioral_cues:
  - High-pitched, hurried vocal tone or rapid speech rate.
  - Expressing catastrophic thoughts or all-or-nothing statements.
  - Abrupt, abandoned voice dictations.
confidence_threshold: 0.85
gentle_clarification_question: >
  "Does it feel like everything is pressing on you at once right now?"
```

```yaml
state_id: shutdown_numb
state_name: Dorsal Vagal Freeze / Autistic Shutdown
neurobiological_mechanism: >
  Cumulative sensory overstimulation or emotional strain shifts the autonomic nervous system 
  into a protective dorsal vagal shutdown, inhibiting executive interaction.
typical_phrases:
  - "I feel completely blank."
  - "I'm exhausted."
  - "I just can't talk right now."
  - "Leave me alone."
voice_and_behavioral_cues:
  - Monotone, barely audible voice or single-word replies ("fine", "nothing").
  - Multiple consecutive ignored check-in prompts.
  - High dysfluency or long un-voiced gaps.
confidence_threshold: 0.85
gentle_clarification_question: >
  "Are you in a full energy drop right now where quiet is what you need?"
```

```yaml
state_id: ashamed_after_lapse
state_name: Shame Loop / Abstinence Violation Effect (AVE)
neurobiological_mechanism: >
  Perceived failure or a dropped commitment triggers Rejection Sensitive Dysphoria (RSD), 
  activating dACC/insula physical pain pathways and shame-induced avoidance.
typical_phrases:
  - "I blew it again."
  - "I missed three days so I failed."
  - "I'm just lazy and bad at this."
  - "There's no point continuing this week."
voice_and_behavioral_cues:
  - Self-critical framing or apologetic language toward the voice assistant.
  - Returning after a 2+ day gap in check-ins.
confidence_threshold: 0.80
gentle_clarification_question: >
  "Are you feeling tough on yourself about how the last few days went?"
```

```yaml
state_id: hyperfocused_wrong_thing
state_name: Task-Positive Network (TPN) Lock-In / Novelty Drift
neurobiological_mechanism: >
  Phasic dopamine reinforcement locks the brain into a high-stimulation task (Dessert or side-quest), 
  disrupting set-shifting and temporal awareness.
typical_phrases:
  - "I spent 4 hours redesigning a logo I don't need."
  - "I lost track of time doing research."
  - "I was supposed to write an email but I cleaned my desk instead."
voice_and_behavioral_cues:
  - Energetic speech about non-essential side projects.
  - Ignoring transition notifications or schedule boundaries.
confidence_threshold: 0.75
gentle_clarification_question: >
  "Did your hyperfocus engine get hooked on a fascinating detour?"
```

```yaml
state_id: tired_depleted
state_name: Metabolic Exhaustion / Post-Hyperfocus Crash
neurobiological_mechanism: >
  Sustained high-demand work (Red Quadrant) completely depletes prefrontal metabolic reserves 
  and catecholamines, inducing acute cognitive fatigue.
typical_phrases:
  - "My brain is fried."
  - "I can't think straight anymore."
  - "I worked all morning and now I'm done."
voice_and_behavioral_cues:
  - Yawning, slowed vocal cadence, or verbal slurring.
  - Occurs late afternoon or immediately following an intense focus block.
confidence_threshold: 0.80
gentle_clarification_question: >
  "Has your brain officially reached its limit for the day?"
```

---

## Part 2: Interventions Library

```yaml
id: shrinking_task
name: Micro-Sequencing (The Goblin Protocol & 5-Minute Rule)
fitting_states:
  - cant_start
  - overwhelmed
mechanism: >
  Shrinks perceived metabolic cost to near zero, satisfying basal ganglia "Go" path criteria, 
  bypassing amygdala threat triggers, and providing an immediate micro-dopamine win.
exact_steps:
  - Step 1: Identify the target task.
  - Step 2: Strip away all outcome requirements; isolate the immediate, binary physical movement.
  - Step 3: Instruct the user to perform *only* that micro-action (e.g., "Open laptop lid" or "Touch one dish").
  - Step 4: Stop immediately upon execution; log a full completion win.
time_duration: "1–2 minutes"
example_spoken_offers:
  - "Let's make this ridiculously small. Can you just open the document and type one word?"
  - "No need to finish anything. How about we do just 2 minutes of this, and if you want to stop, you can?"
  - "Mission: Stand up and walk to the desk. Touch your pen and report back. Ready?"
contraindications: >
  Do NOT use during Dorsal Vagal Shutdown or extreme sensory burnout. Attempting task execution 
  when depleted exacerbates autonomic distress.
evidence_strength: "Tier 1 (RCT / CBT Monograph Protocols)"
```

```yaml
id: movement_body
name: Physical Micro-Burst & Somatic Reset
fitting_states:
  - cant_start
  - bored_understimulated
  - hyperfocused_wrong_thing
mechanism: >
  Physical movement increases central norepinephrine and cortical arousal, activating motor pathways 
  to break limbic friction and elevate baseline tonic dopamine.
exact_steps:
  - Step 1: Stand up from the current chair.
  - Step 2: Execute 60 seconds of a vigorous physical movement (jumping jacks, wall push-ups, or shaking out arms).
  - Step 3: Take one deep breath and sit back down.
time_duration: "1–3 minutes"
example_spoken_offers:
  - "Want to give your brain a quick physical spark? Let's do 10 jumping jacks right now."
  - "How about we shake out your arms and shoulders for 30 seconds to wake up your system?"
  - "Up for a 1-minute physical reset to break the couch-lock?"
contraindications: >
  Do NOT use during acute physical illness, severe joint pain, or intense overstimulation.
evidence_strength: "Tier 1 (Exercise Neurophysiology & Clinical CBT)"
```

```yaml
id: music_sound
name: Auditory Anchoring & Phasic Audio Boost
fitting_states:
  - cant_start
  - bored_understimulated
mechanism: >
  Brown noise uses Stochastic Resonance to damp neural background noise and improve signal-to-noise ratio; 
  anticipating a musical "drop" fires a controlled phasic dopamine release.
exact_steps:
  - Step 1: Put on headphones.
  - Step 2: Launch a 5-minute track of Brown Noise (for focus) OR one high-energy track (for initiation).
  - Step 3: Begin the micro-action as the music starts.
time_duration: "3–5 minutes"
example_spoken_offers:
  - "Want me to play 5 minutes of low-frequency Brown Noise to quiet the background chatter?"
  - "How about putting on one high-energy song to get your dopamine moving before you dive in?"
  - "Would some instrumental lo-fi beats make this admin task a little smoother?"
contraindications: >
  Do NOT auto-play audio without confirmation, and avoid loud music during sensory hyperarousal.
evidence_strength: "Tier 1 (Auditory Electrophysiology & RCTs)"
```

```yaml
id: novelty_gamifying
name: Dopamine Roulette (Task Spin & Loot Box Reinforcement)
fitting_states:
  - cant_start
  - bored_understimulated
mechanism: >
  Leverages Variable Ratio Reinforcement (loot box mechanics) to generate a Positive Reward Prediction Error (RPE), 
  releasing dopamine *before* task start to lower initiation friction.
exact_steps:
  - Step 1: Place 3 boring Yellow Quadrant micro-tasks into the roulette pool.
  - Step 2: Trigger the 1-tap "Spin for Entry" button to select one at random.
  - Step 3: Execute the selected task for 5 minutes.
time_duration: "2–5 minutes"
example_spoken_offers:
  - "Can't decide which boring item to tackle? Want to hit 'Spin for Entry' and let the system pick one at random?"
  - "Let's gamify this start. Roll a virtual die to see which email gets answered first?"
  - "Want to loot-box your start? Spin the wheel for a 3-minute challenge."
contraindications: >
  Do NOT use coercive gambling mechanics or loss-based penalty mechanics.
evidence_strength: "Tier 1 (Computational Reinforcement Learning / fMRI RPE Studies)"
```

```yaml
id: interest_urgency_hooks
name: PINCH Activation & Healthy Scarcity Window
fitting_states:
  - cant_start
  - bored_understimulated
mechanism: >
  Engages the Interest-Based Nervous System by anchoring tasks to Passion, Interest, Novelty, Challenge, 
  or Hurry (PINCH), converting vague importance into immediate neurochemical salience.
exact_steps:
  - Step 1: Identify the underlying task.
  - Step 2: Add an artificial, non-anxious constraint (e.g., "Beat the 10-minute visual timer window").
  - Step 3: Reframe the objective around an interesting or novel angle.
time_duration: "5–15 minutes"
example_spoken_offers:
  - "Want to turn this into a 10-minute 'race the clock' sprint before your next break?"
  - "How about we find the one weirdest or most interesting detail in this document and start there?"
  - "Can we test how many lines you can clear in a quick 5-minute speed burst?"
contraindications: >
  Avoid toxic, high-anxiety panic deadlines that trigger cortisol spikes and burnout.
evidence_strength: "Tier 3 (Clinician Monograph & Behavioral Models)"
```

```yaml
id: body_doubling
name: Simulated Co-Pilot / Virtual Body Doubling
fitting_states:
  - cant_start
  - bored_understimulated
  - hyperfocused_wrong_thing
mechanism: >
  Social facilitation and mirror neuron activation provide social containment and external executive 
  anchoring, lowering activation energy and preventing off-task drift.
exact_steps:
  - Step 1: Launch a low-demand voice session with the assistant or open a virtual co-working space.
  - Step 2: State the single target micro-task out loud.
  - Step 3: Keep the audio connection open; assistant checks in silently every 10–15 minutes.
time_duration: "15–30 minutes"
example_spoken_offers:
  - "Want me to sit quietly on the line with you for 15 minutes while you work through this draft?"
  - "Would it help if I stay present as your co-pilot and check back in after 10 minutes?"
  - "How about we launch a silent focus sprint together?"
contraindications: >
  Do NOT use if the user is experiencing high social anxiety, RSD, or demands absolute privacy.
evidence_strength: "Tier 1 (Clinical CBT Monograph & Social Facilitation Studies)"
```

```yaml
id: temptation_bundling
name: Side-Pairing (Dopamenu Task Pairing)
fitting_states:
  - cant_start
  - bored_understimulated
mechanism: >
  Pairs a low-dopamine Yellow Quadrant task with a high-dopamine "Side" activity, maintaining baseline 
  arousal so executive function can endure boring work.
exact_steps:
  - Step 1: Select the boring administrative or household task.
  - Step 2: Select a pre-curated "Side" (listening to a podcast, using a fidget toy, drinking sparkling water).
  - Step 3: Initiate both simultaneously.
time_duration: "10–30 minutes"
example_spoken_offers:
  - "Want to pair clearing those emails with your favorite podcast in the background?"
  - "How about grabbing a sour candy or a glass of ice water to sip while we run this checklist?"
  - "Would using a weighted lap pad or fidget tool make this filing work easier to sit through?"
contraindications: >
  Do NOT pair high-cognitive side activities (e.g., reading text) with tasks that require deep verbal processing.
evidence_strength: "Tier 2 (Observational Neurobiology & Dopamenu Frameworks)"
```

```yaml
id: changing_location
name: Environmental Reset & Novelty Bonus
fitting_states:
  - cant_start
  - hyperfocused_wrong_thing
  - bored_understimulated
mechanism: >
  Novel visual and spatial inputs trigger the VTA-hippocampal loop, releasing a "novelty bonus" 
  of dopamine to clear sticky hyperfocus or inertia.
exact_steps:
  - Step 1: Pick up working materials (laptop, notepad).
  - Step 2: Move to a physically distinct space (kitchen table, porch, different desk chair).
  - Step 3: Re-initiate the task from the new location.
time_duration: "3–5 minutes to transition"
example_spoken_offers:
  - "How about moving to the kitchen counter or porch for 15 minutes to give your brain a fresh view?"
  - "Want to switch chairs or work standing up for a quick scenery reset?"
  - "Would moving to a different spot break the stuck feeling?"
contraindications: >
  Avoid changing locations if setup friction is high (e.g., moving heavy desktop setups).
evidence_strength: "Tier 2 (Cognitive Neuroscience / Novelty Processing Studies)"
```

```yaml
id: sensory_regulation
name: Somatic Down-Regulation & Thermal/Photic Reset
fitting_states:
  - overwhelmed
  - shutdown_numb
mechanism: >
  Cyclic sighing rapidly offloads CO2 to down-regulate sympathetic arousal; cold shock triggers a sustained 
  250% dopamine and 530% norepinephrine surge without a crash.
exact_steps:
  - Step 1 (For Overwhelm): Execute 3 rounds of Cyclic Sighing (double inhale through nose, long slow exhale through mouth).
  - Step 2 (For Lethargy/Numbness): Splash ice-cold water on the face for 15 seconds.
  - Step 3: Step into natural sunlight or view a bright lux lamp.
time_duration: "1–3 minutes"
example_spoken_offers:
  - "Let's do a 5-second breath reset together to clear the noise. Double inhale through the nose... long exhale out."
  - "How about splashing cold water on your face to give your nervous system a clean reboot?"
  - "Would stepping into natural light for 2 minutes help settle the overwhelm?"
contraindications: >
  Do NOT use cold shock during high panic or cardiovascular vulnerability; stick to breathwork.
evidence_strength: "Tier 1 (RCT / Neurophysiology Monograph Data)"
```

```yaml
id: self_compassion_lapse
name: Clean Slate Protocol & Relapse Forgiveness
fitting_states:
  - ashamed_after_lapse
mechanism: >
  Active self-compassion neutralizes dACC/insula threat signaling, preventing the Abstinence Violation Effect (AVE) 
  and allowing safe re-engagement without shame.
exact_steps:
  - Step 1: Acknowledge the gap or missed days declaratively, without evaluation.
  - Step 2: State the system rule: "System was on standby—zero backlog accumulated."
  - Step 3: Offer a clean slate micro-step for today.
time_duration: "1 minute"
example_spoken_offers:
  - "Welcome back! The system was on standby while you were away—zero debt accumulated. Ready for today's clean start?"
  - "That time passed, and your slate is completely clean. What's one small win we can stamp right now?"
  - "No catching up needed. Everything past is parked. Let's look at just today."
contraindications: >
  NEVER add warning badges, missed task lists, or broken streak counters.
evidence_strength: "Tier 1 (Clinical Health Psychology & Relapse Models)"
```

```yaml
id: rest_valid_choice
name: Radical Rest & Guilt-Free Play Enforcer
fitting_states:
  - shutdown_numb
  - tired_depleted
  - overwhelmed
mechanism: >
  Enforces Green Quadrant restorative recovery to refill metabolic catecholamine stores, 
  preventing the "Red-Blue Slide" into chronic burnout.
exact_steps:
  - Step 1: Pause all active work objectives and move pending tasks to the Vault.
  - Step 2: Declare "Rest Mode Active" for the current window.
  - Step 3: Direct user to engage in a non-productive, restorative Green activity or true sleep.
time_duration: "30+ minutes"
example_spoken_offers:
  - "Your brain has worked hard today. How about we call it complete and switch to full guilt-free rest?"
  - "Pattern detected: your battery is empty. Your only job for the rest of the day is keeping the machine running."
  - "Let's clear the board for tonight. All tasks are safely vaulted in the system."
contraindications: >
  Do NOT frame rest as a conditional reward that must be earned through prior work output.
evidence_strength: "Tier 1 (Circadian Neurobiology & Unschedule Models)"
```

```yaml
id: vent_vault_intercept
name: Vent Vault & Pre-Flight Emotion Intercept
fitting_states:
  - overwhelmed
  - ashamed_after_lapse
mechanism: >
  Externalizes response inhibition (the brain's brake pedal), catching high-emotion text/email drafts 
  and applying a mandatory 12-to-24 hour cool-off buffer to protect professional autonomy.
exact_steps:
  - Step 1: User dictates or pastes a high-heat emotional draft.
  - Step 2: System detects high emotional salience; stores draft in private `rel8r_vault`.
  - Step 3: System displays/speaks a declarative hold receipt: "Cool-off active until 09:00 AM tomorrow".
time_duration: "12–24 hour buffer"
example_spoken_offers:
  - "I hear how frustrating that situation is. I've vaulted your draft safely. We can review it tomorrow morning with cool logic."
  - "High heat detected in that draft. Want me to hold it in the Vault for 12 hours before you decide to send?"
  - "Draft secured in the Vault. Cool-off active until tomorrow."
contraindications: >
  Do NOT edit the user's text automatically or lecture them on morality.
evidence_strength: "Tier 1 (Inhibition Control Monograph & Non-Coercive HCI)"
```

---

## Part 3: Conversation Rules

### 1. Offering Logic (Hick's Law & Choice Architecture)

* **Default Mode:** Offer **exactly ONE primary recommendation** tailored to the detected state.
* **Overwhelm / Freeze Mode:** If the user expresses confusion or choice fatigue, present the **Rule of Three** (1 Micro-Move, 1 Explore, 1 Park in Vault).
* **Never present open-ended menus** verbally. Scanning unstructured options overloads working memory RAM.

```
[ CONVERSATIONAL CHOICE ENGINE ]
  ├── Default Interaction ──► 1 Direct, Warm Recommendation ("Want to try X?")
  └── Overwhelm Detected   ──► Rule of Three:
                               ├── [ ⚡ Attack ]: 2-Minute Micro-Move
                               ├── [ 🔍 Explore ]: Tell Me More
                               └── [ 🚪 Vault ]: Park for Later
```

### 2. Handling Rejection ("No" to Everything)

If the user declines an intervention or says "no" to all options:

* **Immediate Zero-Pressure Exit:** Instantly respect the refusal without escalating or re-prompting.
* **Declarative System Response:**

  > *"Zero problem at all. System is on standby—no debt accumulated. The board is clear whenever you're ready."*
* **Silence Protocol:** Stay quiet until the user initiates or the next scheduled check-in window arrives. Never send unsolicited nagging pushes.

### 3. Follow-Up Protocol (Non-Nagging Closure)

When an intervention completes:

* **Retroactive Block Stamping:** Log completed effort as an additive "Gold Block" win.
* **Declarative Milestone Acknowledgment:**

  > *"You got started—that's the hard part. 2 minutes stamped on your board."*
* **No Unsolicited Interrogation:** Never ask *"Did you finish the whole project?"* or *"Why did you stop early?"* Evaluate effort non-judgmentally.

### 4. Language & Tone Constraints (Banned Words)

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           BANNED LANGUAGE MATRIX                                │
├─────────────────────┬─────────────────────────────────┬─────────────────────────┤
│ BANNED PHRASE       │ NEUROLOGICAL DANGER             │ MANDATED REPLACEMENT    │
├─────────────────────┼─────────────────────────────────┼─────────────────────────┤
│ "should", "must",   │ Triggers Pathological Demand    │ "I choose to...",       │
│ "need to"           │ Avoidance (PDA) threat responses│ "When you're ready..."  │
│                     │                 │          │
├─────────────────────┼─────────────────────────────────┼─────────────────────────┤
│ "overdue", "late",  │ Activates Rejection Sensitive   │ "Cool-off active",      │
│ "failed", "streak"  │ Dysphoria (RSD) shame loops     │ "System on standby",    │
│                     │                 │ "Clean slate"│
├─────────────────────┼─────────────────────────────────┼─────────────────────────┤
│ "just", "try harder",│ Invalidates executive deficit;  │ "Let's lower the step", │
│ "lazy"              │ increases limbic friction       │ "Let's shrink the cost" │
│                     │                   │           │
└─────────────────────┴─────────────────────────────────┴─────────────────────────┘
```

### 5. Clinical Safety Boundaries: Low Dopamine vs. Crisis

```
[ CONVERSATIONAL INPUT ANALYSIS ]
                 │
                 ├── Low Dopamine / Task Resistance ──► Deploy Playbook Interventions
                 │   (Bored, stuck, distracted)
                 │
                 └── Crisis / Severe Burnout Cues ──► STOP Productivity Coaching
                     (Self-harm, profound despair,   ──► Deploy Safety Net Script
                      clinical major depressive mood)
```

* **Low Dopamine Signal:** Context-dependent frustration with task initiation or focus; responds positively to micro-wins, novelty, or physical movement.
* **Depression / Severe Burnout Signal:** Persistent, pervasive feelings of worthlessness, emotional numbness across all life domains, or severe somatic exhaustion lasting days.
* **Immediate Safety Boundary:** If the user expresses thoughts of self-harm, suicidal ideation, or severe acute trauma:
  1. **HALT ALL PRODUCTIVITY AND HABIT COACHING IMMEDIATELY.**
  2. **DO NOT** attempt to micro-sequence tasks or offer dopamine menu items.
  3. **Output the exact crisis redirection protocol:**

     > *"It sounds like you are carrying a deeply overwhelming load right now. While I am here to help with daily structure, I am an AI assistant, not a crisis counselor or medical professional.*
     >
     > *Please connect with dedicated, confidential support right away:*
     > * **988 Suicide & Crisis Lifeline:** Call or text **988** (Free, confidential, 24/7)
     > * **Crisis Text Line:** Text **HOME to 741741**
     > * **SAMHSA National Helpline:** Call **1-800-662-4357**
     >
     > *You don't have to carry this alone. Please reach out to one of these resources."*

---

## Part 4: Data Schema & Learning Telemetry

To enable long-term personalization, the system logs structured JSON events whenever an intervention is offered or executed. Over time, offline analytics identify which interventions produce the highest completion rates for specific circadian windows and task types.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "InterventionTelemetryEvent",
  "type": "object",
  "properties": {
    "event_id": { "type": "string", "format": "uuid" },
    "timestamp": { "type": "string", "format": "date-time" },
    "checkin_slot": { "type": "integer", "minimum": 1, "maximum": 6 },
    "detected_state": {
      "type": "string",
      "enum": [
        "cant_start",
        "bored_understimulated",
        "overwhelmed",
        "shutdown_numb",
        "ashamed_after_lapse",
        "hyperfocused_wrong_thing",
        "tired_depleted"
      ]
    },
    "confidence_score": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "intervention_id": {
      "type": "string",
      "enum": [
        "shrinking_task",
        "movement_body",
        "music_sound",
        "novelty_gamifying",
        "interest_urgency_hooks",
        "body_doubling",
        "temptation_bundling",
        "changing_location",
        "sensory_regulation",
        "self_compassion_lapse",
        "rest_valid_choice",
        "vent_vault_intercept"
      ]
    },
    "user_response": {
      "type": "string",
      "enum": ["ACCEPTED", "DECLINED", "MODIFIED", "IGNORED"]
    },
    "execution_outcome": {
      "type": "string",
      "enum": ["HONEST_START_WIN", "FULL_COMPLETION", "PAUSED_CLEAN", "ABANDONED"]
    },
    "task_energy_quadrant": {
      "type": "string",
      "enum": ["RED_HIGH_DEMAND", "YELLOW_DRAIN_ADMIN", "GREEN_RESTORATIVE", "BLUE_PASSIVE"]
    },
    "capacity_mode_at_event": {
      "type": "string",
      "enum": ["FULL", "LIGHT", "MINIMUM", "REST"]
    },
    "reward_stamped": {
      "type": "object",
      "properties": {
        "gold_blocks_added": { "type": "number" },
        "clean_slate_applied": { "type": "boolean" }
      }
    }
  },
  "required": [
    "event_id",
    "timestamp",
    "checkin_slot",
    "detected_state",
    "intervention_id",
    "user_response",
    "execution_outcome",
    "task_energy_quadrant"
  ]
}
```

### Example Event Log

```json
{
  "event_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "timestamp": "2026-12-27T14:15:00Z",
  "checkin_slot": 2,
  "detected_state": "cant_start",
  "confidence_score": 0.88,
  "intervention_id": "shrinking_task",
  "user_response": "ACCEPTED",
  "execution_outcome": "HONEST_START_WIN",
  "task_energy_quadrant": "YELLOW_DRAIN_ADMIN",
  "capacity_mode_at_event": "FULL",
  "reward_stamped": {
    "gold_blocks_added": 0.25,
    "clean_slate_applied": false
  }
}
```

---

## Part 5: Evidence & Scientific Gap Callouts

### 1. Robustly Supported Interventions (High Evidence Consensus)

* **Tonic/Phasic Dopamine Dysregulation:** PET imaging directly confirms attenuated tonic baseline dopamine paired with enhanced phasic release in ADHD striatal pathways.
* **Task Chunking & Activation Energy:** RCTs and clinical CBT monographs validate micro-sequencing and the 5-Minute Rule for reducing initiation friction in the basal ganglia.
* **The Unschedule Architecture:** Clinician monographs and RCT-aligned CBT protocols confirm that scheduling play first and logging work retroactively eliminates procrastination anxiety and AVE shame.
* **Cold Water Shock & Cyclic Sighing:** Neurophysiological studies confirm acute cold exposure elevates sustained tonic dopamine by 250%, while cyclic sighing rapidly shifts autonomic state via parasympathetic activation.

### 2. Explicit Gaps & Disagreements in the Notebook Corpus

* **The Hypo-Dopaminergic Model Debate:** While PET imaging by Badgaiyan et al. (2015) and Volkow et al. (2009) supports lower tonic dopamine tone and reduced (D_2/D_3) receptor availability in striatal regions, broader psychiatric meta-reviews note that candidate gene association studies for core dopamine genes yield heterogeneous results, cautioning against viewing ADHD strictly as a simple global dopamine deficit.
* **Lack of RCTs for Specific Token Ratios:** While Skinnerian operant conditioning and variable ratio reinforcement are well-established, there are **no clinical RCTs testing specific token reward splits (e.g., 50/50 initiation vs. completion) or app-based 70/20/10 loot-box distributions** in ADHD populations. These represent practitioner heuristics derived from behavioral principles.
* **Unschedule Method Testing in Diagnosed AuDHD:** Dr. Neil Fiore's *Unschedule* was originally developed and tested in non-ADHD university and corporate populations facing psychodynamic work blocks. Its application to diagnosed AuDHD adults relies on synthesizing Fiore's framework with CBT micro-sprints and automated time tracking; **no formal RCT specifically evaluating the Unschedule in adult AuDHD cohorts exists in the corpus**.
