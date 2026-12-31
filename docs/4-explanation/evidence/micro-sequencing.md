# Micro-sequencing architecture

**What this is:** the owner's NotebookLM ADHD research, copied word for word.
**Why it exists:** it is the evidence behind `flow/micro_sequence.py`.
**Benefits:** the reasoning stays with the code, with nothing summarized or softened.
**How to use it:** read it for the why. Sample code in it is reference only; where it differs from [the decisions](../../arc42/decisions.md), the decision wins.
**One next step:** compare a change to `flow/micro_sequence.py` with [the decisions](../../arc42/decisions.md).

## Attribution

<!-- fill {{part:credit-adapts}} -->
This project adapts Dan Koe's "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda's [breakdown](https://www.instagram.com/share/BAgcXOvWs7).
<!-- /fill -->

Source: ticket COA-1426, attached document "Micro-sequencing architecture (Oliver's NotebookLM ADHD corpus)", 2026-12-27. Everything below the line is the document as attached; only ticket links are written as plain ids.

---

Source: Oliver's NotebookLM ADHD corpus, pasted by Oliver 2026-12-27 22:20Z. Verbatim. The sample Python is reference only (see COA-1426).

---

Here is the complete **Micro-Sequencing Architecture**, detailing its neurobiological foundations, code implementation, data models, and the exact deterministic state-machine logic required to trigger it when an ADHD or AuDHD user experiences initiation paralysis.

---

### 1. Neurobiological Foundations & Rationale

Micro-Sequencing (clinically referred to as **Task Decomposition**, **Chunking**, or **The Goblin Protocol**) functions as a manual executive function prosthetic that overrides task initiation paralysis.

```
[ Vague / Large Goal: "Clean Kitchen" ]
                 │
                 ▼
┌─────────────────────────────────────────────────────────┐
│ BASAL GANGLIA: High Predicted Cost ──► "No-Go" Inhibits  │
│ AMYGDALA: Threat Signal ("Wall of Awful") ──► Freeze     │
└─────────────────────────────────────────────────────────┘
                 │
                 ▼  (Apply Micro-Sequencing Protocol)
┌─────────────────────────────────────────────────────────┐
│ Granular Nano-Action: "Touch One Dish" / "Open Laptop"  │
│ BASAL GANGLIA: Near-Zero Cost ──► D1 "Go" Pathway Fires │
│ AMYGDALA: Zero Threat ──► Task Positive Network Engaged │
└─────────────────────────────────────────────────────────┘
                 │
                 ▼
[ Micro-Dopamine Release ──► Action Momentum Initialized ]
```

#### Key Neurobiological Mechanisms

1. **Basal Ganglia Cost-Benefit Recalibration:** In ADHD, low baseline (tonic) dopamine leaves the basal ganglia's indirect "No-Go" (D2) pathway dominant over the direct "Go" (D1) pathway. Vague outcome goals (e.g., *"Write Annual Report"*) are perceived as carrying a massive metabolic cost. Micro-Sequencing shrinks the initial task to a micro-movement (e.g., *"Open Laptop"*), reducing predicted effort to near zero so the basal ganglia fires the "Go" signal.
2. **Bypassing the Amygdala's Threat Response:** Abstract, un-chunked goals trigger the amygdala's fear center, creating emotional "freeze" loops known as the *Wall of Awful*. A binary physical step (e.g., *"Touch one mug"*) does not register as a threat, allowing the brain to engage the Task-Positive Network (TPN).
3. **Offloading Working Memory RAM:** ADHD adults cannot hold long multi-step execution sequences in working memory without experiencing cognitive collapse. Micro-Sequencing externalizes the sequence into an immediate, single-item roadmap.
4. **Generating Micro-Dopamine Momentum:** Completing a ridiculously small physical action (e.g., *"Type the title"*) generates an immediate micro-reward (Positive Reward Prediction Error), releasing a pulse of dopamine that fuels the *next* micro-step.

---

### 2. The 4-Phase Interactive Protocol

When Micro-Sequencing launches, the voice agent executes a structured 4-phase dialogue loop (derived from the *Coach Hype / Goblin Protocol*):

* **Phase 1: Validation & Reframing** — *"When a task feels too big, our brain shuts down. Let me shrink it for you."*
* **Phase 2: Granular Deconstruction** — *"That goal is too large. What is the absolute first physical action? Think super small, like 'Open laptop' or 'Stand up'."*
* **Phase 3: Interactive Micro-List Assembly** — Assembles 3–5 physical, binary steps requiring **zero cognitive load**.
* **Phase 4: Single-Focus Action Lock** — *"You no longer have to do the whole task. Your only job right now is step #1. Report back when done."*

---

### 3. Deterministic Trigger Rules

To ensure micro-sequencing is deployed **only when needed**, the system evaluates five deterministic conditions inside the flow runner state machine:

```
                          [ USER TURN INPUT ]
                                   │
      ┌────────────────────────────┼────────────────────────────┐
      ▼                            ▼                            ▼
[ 1. Verbal Cue ]         [ 2. Latency / Stall ]     [ 3. Dropped Block ]
 Matches "stuck",          Silence > 3000 ms or       Commitment dropped
 "can't start", etc.       typing stall > 3x          ──► 2-min fallback
      │                            │                            │
      └────────────────────────────┼────────────────────────────┘
                                   │
                                   ▼
                   [ TRIGGER MICRO-SEQUENCING ]
```

1. **Verbal Cue Matching (High Priority):** Direct speech containing initiation-paralysis trigger phrases (*"I'm stuck"*, *"I can't make myself"*, *"I don't know where to start"*, *"overwhelmed"*, *"too big"*).
2. **Response Latency & Speech Stalls:** Voice pauses exceeding `3000 ms` during execution check-ins, or typing/dictation stall rates exceeding 3x baseline.
3. **Commitment Relapse / Dropped Sprint Fallback:** When a scheduled 30-minute block is dropped, the system deterministically steps down to a 2-to-5 minute "Honest Start" micro-action fallback.
4. **Capacity Mode Alignment:** Automatic activation when high-demand tasks (Red/Yellow energy categories) are initiated while operating under `LIGHT` or `MINIMUM` capacity modes.
5. **Consecutive Inactivity:** Two or more consecutive check-in slots resulting in "Not Yet" or unacknowledged prompts.

---

### 4. Complete Python Implementation

Save this complete implementation to `/workspace/scratch/micro_sequencer.py` (or integrate it into your flow runner).

```python
"""
Get What You Want — Micro-Sequencing Implementation & Deterministic Trigger Engine
Grounded in Basal Ganglia D1/D2 Cost-Benefit Models and Cognitive Task Chunking.
"""

from enum import Enum
import re
from typing import List, Optional
from pydantic import BaseModel, Field

# ------------------------------------------------------------------------------
# Data Models & Schemas
# ------------------------------------------------------------------------------

class EnergyQuadrant(str, Enum):
    RED_HIGH_DEMAND = "RED_HIGH_DEMAND"       # High stimulation / crisis work
    YELLOW_DRAIN_ADMIN = "YELLOW_DRAIN_ADMIN"   # Low stimulation / high effort admin
    GREEN_RESTORATIVE = "GREEN_RESTORATIVE"   # Guilt-free play / recovery
    BLUE_PASSIVE = "BLUE_PASSIVE"             # Passive zombie mode

class CapacityMode(str, Enum):
    FULL = "FULL"
    LIGHT = "LIGHT"
    MINIMUM = "MINIMUM"
    REST = "REST"

class MicroStep(BaseModel):
    step_number: int = Field(..., description="1-indexed sequence position")
    action_text: str = Field(..., description="Binary physical movement instruction")
    estimated_seconds: int = Field(default=120, description="Target duration (120s-300s max)")
    completed: bool = Field(default=False, description="Completion status")

class MicroSequencePlan(BaseModel):
    original_goal: str = Field(..., description="Raw vague goal (the 'Monster')")
    nano_start: str = Field(..., description="First binary physical entry point")
    steps: List[MicroStep] = Field(..., description="List of 3-5 granular steps")
    active_step_index: int = Field(default=0, description="Current focused step index")

class TriggerEvaluationResult(BaseModel):
    should_trigger: bool
    trigger_reason: str
    confidence_score: float

# ------------------------------------------------------------------------------
# Deterministic Trigger Engine
# ------------------------------------------------------------------------------

class MicroSequencingTriggerEvaluator:
    """Evaluates transcript, latency, capacity mode, and task state to trigger micro-sequencing."""

    STUCK_PHRASES = [
        r"\bi['\s]?m stuck\b",
        r"\bcan['\s]?t start\b",
        r"\bcan['\s]?t make myself\b",
        r"\bdon['\s]?t know where to (begin|start)\b",
        r"\btoo (big|scary|much|overwhelming)\b",
        r"\bwall of awful\b",
        r"\bparalyzed\b",
        r"\bfrozen\b",
        r"\bprocrastinating\b",
        r"\bstaring at (my|the) (screen|laptop|desk)\b"
    ]

    @classmethod
    def evaluate(
        cls,
        transcript_text: str,
        speech_pause_ms: int = 0,
        dictation_stall_ratio: float = 1.0,
        current_capacity: CapacityMode = CapacityMode.FULL,
        task_quadrant: Optional[EnergyQuadrant] = None,
        is_dropped_commitment_fallback: bool = False
    ) -> TriggerEvaluationResult:
      
        # Rule 1: Dropped Commitment Fallback (Deterministic 100%)
        if is_dropped_commitment_fallback:
            return TriggerEvaluationResult(
                should_trigger=True,
                trigger_reason="DROPPED_COMMITMENT_FALLBACK",
                confidence_score=1.0
            )

        # Rule 2: Explicit Verbal Trigger Cue
        cleaned_text = transcript_text.lower().strip()
        for pattern in cls.STUCK_PHRASES:
            if re.search(pattern, cleaned_text):
                return TriggerEvaluationResult(
                    should_trigger=True,
                    trigger_reason=f"VERBAL_CUE_MATCH: '{pattern}'",
                    confidence_score=0.95
                )

        # Rule 3: Speech Pause / Latency Threshold (> 3000 ms)
        if speech_pause_ms >= 3000:
            return TriggerEvaluationResult(
                should_trigger=True,
                trigger_reason=f"SPEECH_PAUSE_LATENCY ({speech_pause_ms}ms >= 3000ms)",
                confidence_score=0.85
            )

        # Rule 4: Typing / Dictation Stall Ratio (> 3.0x Baseline)
        if dictation_stall_ratio >= 3.0:
            return TriggerEvaluationResult(
                should_trigger=True,
                trigger_reason=f"DICTATION_STALL_RATIO ({dictation_stall_ratio}x >= 3.0x)",
                confidence_score=0.80
            )

        # Rule 5: High-Demand Task in Low Capacity Mode
        if current_capacity in (CapacityMode.LIGHT, CapacityMode.MINIMUM) and task_quadrant in (EnergyQuadrant.YELLOW_DRAIN_ADMIN, EnergyQuadrant.RED_HIGH_DEMAND):
            return TriggerEvaluationResult(
                should_trigger=True,
                trigger_reason=f"LOW_CAPACITY_HIGH_DEMAND ({current_capacity.value} + {task_quadrant.value})",
                confidence_score=0.90
            )

        return TriggerEvaluationResult(
            should_trigger=False,
            trigger_reason="NO_TRIGGER_CONDITION_MET",
            confidence_score=0.0
        )

# ------------------------------------------------------------------------------
# Micro-Sequencing Generator & Execution Engine
# ------------------------------------------------------------------------------

class MicroSequencerEngine:
    """Deconstructs vague goals into binary physical micro-steps requiring zero cognitive load."""

    @staticmethod
    def generate_plan(vague_goal: str) -> MicroSequencePlan:
        """
        Deconstructs vague goals into 2-minute nano-actions.
        In production, this can be seeded via static rules or LLM prompt template.
        """
        goal_lower = vague_goal.lower()

        # Rule-based fast paths for common ADHD paralysis goals
        if "kitchen" in goal_lower or "dish" in goal_lower:
            steps = [
                MicroStep(step_number=1, action_text="Stand up and walk to the sink.", estimated_seconds=30),
                MicroStep(step_number=2, action_text="Turn on the warm water tap.", estimated_seconds=15),
                MicroStep(step_number=3, action_text="Pick up exactly ONE mug or fork.", estimated_seconds=15),
                MicroStep(step_number=4, action_text="Wash that single item and place it in the rack.", estimated_seconds=60),
            ]
            nano_start = "Stand up and walk to the sink."

        elif "report" in goal_lower or "write" in goal_lower or "doc" in goal_lower:
            steps = [
                MicroStep(step_number=1, action_text="Open laptop lid.", estimated_seconds=15),
                MicroStep(step_number=2, action_text="Open a new blank document.", estimated_seconds=30),
                MicroStep(step_number=3, action_text="Type the document title.", estimated_seconds=45),
                MicroStep(step_number=4, action_text="Write one ugly, imperfect sentence.", estimated_seconds=120),
            ]
            nano_start = "Open laptop lid."

        elif "email" in goal_lower or "inbox" in goal_lower:
            steps = [
                MicroStep(step_number=1, action_text="Open email browser tab.", estimated_seconds=20),
                MicroStep(step_number=2, action_text="Sort inbox by unread.", estimated_seconds=20),
                MicroStep(step_number=3, action_text="Open the oldest unread email.", estimated_seconds=20),
                MicroStep(step_number=4, action_text="Read only the first line.", estimated_seconds=60),
            ]
            nano_start = "Open email browser tab."

        else:
            # Universal Default Deconstruction
            steps = [
                MicroStep(step_number=1, action_text=f"Open workspace/file for '{vague_goal}'.", estimated_seconds=60),
                MicroStep(step_number=2, action_text="Set a 2-minute visual timer.", estimated_seconds=15),
                MicroStep(step_number=3, action_text="Execute 1 binary physical move.", estimated_seconds=120),
            ]
            nano_start = f"Open workspace for '{vague_goal}'."

        return MicroSequencePlan(
            original_goal=vague_goal,
            nano_start=nano_start,
            steps=steps,
            active_step_index=0
        )

    @staticmethod
    def get_phase_4_spoken_prompt(plan: MicroSequencePlan) -> str:
        """Returns the Phase 4 Action Lock spoken script."""
        first_step = plan.steps
        return (
            f"Goal '{plan.original_goal}' is too big right now. Let's shrink it. "
            f"You don't have to finish anything. Your ONLY job right now is Step 1: "
            f"'{first_step.action_text}'. Report back when that single move is done."
        )

# ------------------------------------------------------------------------------
# Test & Execution Verification
# ------------------------------------------------------------------------------

if __name__ == "__main__":
    print("--- 1. Evaluating Deterministic Triggers ---")

    test_cases = [
        {"text": "I'm stuck on this report", "pause": 500, "stall": 1.0, "cap": CapacityMode.FULL, "quad": None, "fallback": False},
        {"text": "Everything is fine", "pause": 3500, "stall": 1.0, "cap": CapacityMode.FULL, "quad": None, "fallback": False},
        {"text": "Just doing some admin work", "pause": 500, "stall": 1.0, "cap": CapacityMode.LIGHT, "quad": EnergyQuadrant.YELLOW_DRAIN_ADMIN, "fallback": False},
        {"text": "Sure I will try", "pause": 200, "stall": 1.0, "cap": CapacityMode.FULL, "quad": None, "fallback": True},
        {"text": "Working on my goals", "pause": 500, "stall": 1.0, "cap": CapacityMode.FULL, "quad": None, "fallback": False},
    ]

    for tc in test_cases:
        res = MicroSequencingTriggerEvaluator.evaluate(
            transcript_text=tc["text"],
            speech_pause_ms=tc["pause"],
            dictation_stall_ratio=tc["stall"],
            current_capacity=tc["cap"],
            task_quadrant=tc["quad"],
            is_dropped_commitment_fallback=tc["fallback"]
        )
        status_str = "TRIGGERED" if res.should_trigger else "IGNORED"
        print(f"[{status_str:<9}] Score: {res.confidence_score:.2f} | Reason: {res.trigger_reason}")

    print("\n--- 2. Generating Micro-Sequencing Plan & Spoken Lock ---")
    goal = "Clean the kitchen disaster"
    plan = MicroSequencerEngine.generate_plan(goal)
    print(f"Original Goal: {plan.original_goal}")
    print(f"Nano-Start:    {plan.nano_start}")
    print("Micro-Steps:")
    for step in plan.steps:
        print(f"  {step.step_number}. {step.action_text} ({step.estimated_seconds}s)")

    print("\nSpoken Lock Script:")
    print(f'"{MicroSequencerEngine.get_phase_4_spoken_prompt(plan)}"')
```

---

### Key Takeaways for Deployment

1. **Zero-Debt Reward Structure:** Completing even Step #1 (*"Stand up"*) counts as an **"Honest Start"**, earning a 50% PX token reward and stamping a retroactive Gold Block win.
2. **5-Minute Hard Ceiling:** Micro-steps are restricted to **2-to-5 minutes maximum**. If a step exceeds 5 minutes, it is still too large and must be split again.
3. **Declarative Voice Framing:** Never say *"You need to clean the kitchen"*. Say: *"Your only job right now is to touch one dish"*. This preserves user autonomy and bypasses Pathological Demand Avoidance (PDA).
