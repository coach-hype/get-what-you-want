# Capacity mode step-down

**What this is:** the owner's NotebookLM ADHD research, copied word for word.
**Why it exists:** it is the evidence behind `flow/capacity.py`.
**Benefits:** the reasoning stays with the code, with nothing summarized or softened.
**How to use it:** read it for the why. Sample code in it is reference only; where it differs from [the decisions](../../arc42/decisions.md), the decision wins.
**One next step:** compare a change to `flow/capacity.py` with [the decisions](../../arc42/decisions.md).

## Attribution

<!-- fill {{part:credit-adapts}} -->
This project adapts Dan Koe's "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda's [breakdown](https://www.instagram.com/share/BAgcXOvWs7).
<!-- /fill -->

Source: ticket COA-1424, attached document "Capacity mode step-down (Oliver's NotebookLM ADHD corpus)", 2026-12-27. Everything below the line is the document as attached; only ticket links are written as plain ids.

---

Source: Oliver's NotebookLM ADHD corpus, pasted by Oliver 2026-12-27 23:16Z. Verbatim. COA-1424 says where its sample code must change to fit the repo and where Oliver's fixed decisions win.

---

## Part 1

**Yes, absolutely add that to COA-1424.**

That fills the exact gap left by COA-1419 and creates an elegant, neuro-adaptive feedback loop.

Here is why this specific design is so strong from both an architectural and user-experience standpoint:

1. **Prosthetic Interoception (Alexithymia Support):** Autistic and ADHD adults frequently experience alexithymia and impaired interoceptive awareness—meaning they often don't realize they've entered severe physical depletion or sensory overload until they've already crashed. Having the detection playbook notice `tired_depleted` or `shutdown_numb` and offer a step-down acts as an essential external interoceptive mirror.
2. **PDA-Safe Autonomy:** Requiring explicit confirmation (*"only on the person's yes"*) guarantees the system remains non-coercive. It never forces a mode shift or assumes disability, preserving full user agency.
3. **Clean Baseline & Deterministic Persistence:** Defaulting to `FULL` keeps initialization simple, and persisting the confirmed change in `store.db` immediately adjusts downstream behaviors across the entire stack:
   * **Voice Adapter:** Expands VAD silence windows (from 2200 ms up to 3500 ms) so the user isn't rushed.
   * **Dialogue Policy:** Suppresses non-essential check-ins and complex prompt cards.
   * **Intervention Engine:** Prioritizes restorative Green Zone rest or 2-minute Nano-Actions.

Adding this proposal to **COA-1424** completes the capacity framework cleanly without introducing unmanaged scope.
In **Light Mode**, the Voice Activity Detection (VAD) engine applies a **1.25x low-capacity multiplier** to baseline silence thresholds, expanding grace windows to prevent premature voice truncation during speech dysfluency or low-energy pauses:

* **Standard Check-Ins:** The silence threshold increases from the **2200 ms** baseline to **2750 ms** (`2200 ms * 1.25`).
* **Deep Reflection Turns (AM/PM Lenses):** The threshold expands from \~2970 ms up to the **3500 ms hard ceiling** (`2200 ms * 1.35 * 1.25 = 3712.5 ms`, clamped at 3500 ms).
* **Action Assents ("Log it?"):** Moves from **1760 ms** up to **2200 ms**.
* **Mid-Sentence Dysfluencies:** If the acoustic processor detects filler words (e.g., *"um"*, *"uh"*), an additional **+500 ms** buffer is tacked onto the active threshold.

This ensures that when a user is low on dopamine or experiencing brain fog, the system patiently waits for working memory retrieval rather than cutting them off mid-thought.

---

## Part 2

Here is the exact implementation spec and ticket update to add to **COA-1424**:

# Ticket Specification: COA-1424 — Capacity Mode Step-Down & Persistence Handler

## Objective

Implement dynamic, non-coercive capacity mode step-down handling (`FULL` (\\rightarrow) `LIGHT` (\\rightarrow) `MINIMUM` (\\rightarrow) `REST`). When the detection engine identifies `tired_depleted` or `shutdown_numb` states, the system offers a 1-tap/spoken step-down. Upon explicit user assent, the new mode is persisted to `store.db` and immediately updates downstream VAD timings, dialogue policies, and intervention selection.

## 1. Database Schema & Store API Update (`store.py`)

Add a dedicated `system_capacity_state` table to `store.db` to maintain the active capacity mode state across restarts.

```sql
-- DDL for system_capacity_state table in store.py
CREATE TABLE IF NOT EXISTS system_capacity_state (
    profile_id TEXT PRIMARY KEY DEFAULT 'default_profile',
    capacity_mode TEXT NOT NULL DEFAULT 'FULL',
    updated_at TEXT NOT NULL,
    trigger_reason TEXT NOT NULL
);
```

### Python Store Gateway Functions

```python
def get_current_capacity_mode(self) -> CapacityMode:
    """Returns the persisted capacity mode, defaulting to FULL if uninitialized."""
    with self.engine._get_connection() as conn:
        res = conn.execute(
            "SELECT capacity_mode FROM system_capacity_state WHERE profile_id = 'default_profile'"
        ).fetchone()
        if res:
            return CapacityMode(res["capacity_mode"])
        return CapacityMode.FULL

def set_capacity_mode(self, mode: CapacityMode, reason: str) -> None:
    """Persists a confirmed capacity mode update."""
    now_iso = datetime.now(timezone.utc).isoformat()
    with self.engine._get_connection() as conn:
        conn.execute(
            """
            INSERT INTO system_capacity_state (profile_id, capacity_mode, updated_at, trigger_reason)
            VALUES ('default_profile', ?, ?, ?)
            ON CONFLICT(profile_id) DO UPDATE SET
                capacity_mode = excluded.capacity_mode,
                updated_at = excluded.updated_at,
                trigger_reason = excluded.trigger_reason
            """,
            (mode.value, now_iso, reason)
        )
        conn.commit()
```

## 2. State-Machine Step-Down Logic (`capacity_manager.py`)

```python
"""
Capacity Mode Step-Down Transition Evaluator
"""
from enum import Enum
from typing import Optional, Tuple
from pydantic import BaseModel

class CapacityMode(str, Enum):
    FULL = "FULL"
    LIGHT = "LIGHT"
    MINIMUM = "MINIMUM"
    REST = "REST"

class CapacityStepDownEvaluator:

    @staticmethod
    def evaluate_step_down(
        current_mode: CapacityMode,
        detected_state: str,
        confidence: float
    ) -> Optional[Tuple[CapacityMode, str]]:
        """
        Determines if a step-down offer should be proposed.
        Returns (target_mode, spoken_offer_text) or None.
        """
        if confidence < 0.80 or current_mode in (CapacityMode.MINIMUM, CapacityMode.REST):
            return None

        if detected_state == "tired_depleted":
            if current_mode == CapacityMode.FULL:
                target = CapacityMode.LIGHT
                offer = (
                    "Sounds like your system is running low on gas right now. "
                    "Want to switch to Light Mode for the rest of the day? "
                    "We'll keep check-ins super short and give you extra breathing room."
                )
                return target, offer
            elif current_mode == CapacityMode.LIGHT:
                target = CapacityMode.MINIMUM
                offer = (
                    "Your energy feels pretty empty right now. Should we drop into Minimum Mode? "
                    "Just 1-tap wins and zero heavy prompt cards until you're rested."
                )
                return target, offer

        elif detected_state == "shutdown_numb":
            target = CapacityMode.MINIMUM
            offer = (
                "Noticeable brain fog detected. Want me to switch us to Minimum Mode right now "
                "and put all complex check-ins on standby?"
            )
            return target, offer

        return None
```

## 3. Conversational Dialogue & Assent Flow

```
[ Playbook Detects: "tired_depleted" (Confidence >= 0.80) ]
                            │
                            ▼
[ Evaluate Target Mode: FULL ──► LIGHT ]
                            │
                            ▼
[ Speak Non-Coercive Offer ]:
  "Sounds like your system is running low on gas right now.
   Want to switch to Light Mode for the rest of the day?"
                            │
           ┌────────────────┴────────────────┐
           ▼                                 ▼
   [ User Says "Yes" / Taps ]         [ User Says "No" / Skips ]
           │                                 │
           ▼                                 ▼
1. store.set_capacity_mode(LIGHT)     1. Maintain current mode
2. Downstream Cascades Apply          2. Proceed with standard response
```

## 4. System-Wide Downstream Cascades

Once `set_capacity_mode()` persists a new state, downstream components adapt instantly:

| System Module | Behavior in `FULL` Mode | Behavior in `LIGHT` / `MINIMUM` Mode |
| -- | -- | -- |
| **Voice Adapter (VAD)** | 2200 ms standard silence timeout | Expands to **3500 ms ceiling** (prevents truncation during speech dysfluency) |
| **Dialogue Policy** | Standard multi-turn check-in cards | Truncates to **1-sentence micro-prompts** |
| **Intervention Engine** | Full menu options | Defaults to **Green Zone Rest** or **2-Minute Nano-Actions** |
| **Commitments Ledger** | Allows multi-lane updates | Auto-parks unworked tasks directly to `PARK_VAULT` |

💡 **COA-1424 is ready for implementation.** Would you like to write the unit test suite for `capacity_manager.py` next, or integrate this into the main flow runner ticket?

---

## Part 3

To implement **Capacity Mode persistence** cleanly in `store.py`, we add a dedicated `system_capacity_state` table to `store.db` alongside two gateway methods in `DataStore`.

This ensures that once a user confirms a step-down during fatigue or shutdown, the state survives app reboots and instantly adjusts downstream parameters (VAD silence windows, prompt card truncation, and intervention selection).

### 1. Database Table DDL (`store.py`)

Add the `system_capacity_state` schema inside `StorageEngine._init_db()`:

```sql
-- DDL added to _init_db() in store.py
CREATE TABLE IF NOT EXISTS system_capacity_state (
    profile_id TEXT PRIMARY KEY DEFAULT 'default_profile',
    capacity_mode TEXT NOT NULL DEFAULT 'FULL' CHECK(capacity_mode IN ('FULL', 'LIGHT', 'MINIMUM', 'REST')),
    updated_at TEXT NOT NULL,
    trigger_reason TEXT NOT NULL
);
```

### 2. Pydantic Contract & Enum (`store.py`)

Ensure `CapacityMode` is defined and declare the row contract:

```python
class CapacityMode(str, Enum):
    FULL = "FULL"         # 🟢 Full capacity: standard pacing & cards
    LIGHT = "LIGHT"       # 🟡 Moderate capacity: 1-tap approvals, truncated reply windows
    MINIMUM = "MINIMUM"   # 🟠 High fatigue/fog: 1-tap card defense, max VAD silence
    REST = "REST"         # 🔴 Shutdown/Meltdown: 0 demands, full standby

class CapacityStateRow(BaseModel):
    """Row contract for system capacity persistence."""
    profile_id: str = "default_profile"
    capacity_mode: CapacityMode = CapacityMode.FULL
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    trigger_reason: str
```

### 3. Gateway Retrieval & Mutation API (`DataStore` in `store.py`)

Add these deterministic methods to the `DataStore` class:

```python
class DataStore:
    # ... existing methods ...

    def get_current_capacity_mode(self) -> CapacityMode:
        """
        Retrieves the active capacity mode from store.db.
        Defaults to CapacityMode.FULL if uninitialized.
        """
        with self.engine._get_connection() as conn:
            row = conn.execute(
                "SELECT capacity_mode FROM system_capacity_state WHERE profile_id = 'default_profile'"
            ).fetchone()
            if row:
                return CapacityMode(row["capacity_mode"])
            return CapacityMode.FULL

    def set_capacity_mode(self, mode: CapacityMode, reason: str) -> CapacityStateRow:
        """
        Persists a confirmed capacity mode transition (atomic UPSERT).
        """
        now = datetime.now(timezone.utc)
        record = CapacityStateRow(
            profile_id="default_profile",
            capacity_mode=mode,
            updated_at=now,
            trigger_reason=reason
        )
      
        with self.engine._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO system_capacity_state (profile_id, capacity_mode, updated_at, trigger_reason)
                VALUES ('default_profile', ?, ?, ?)
                ON CONFLICT(profile_id) DO UPDATE SET
                    capacity_mode = excluded.capacity_mode,
                    updated_at = excluded.updated_at,
                    trigger_reason = excluded.trigger_reason
                """,
                (record.capacity_mode.value, record.updated_at.isoformat(), record.trigger_reason)
            )
            conn.commit()
          
        logger.info("Capacity mode updated: %s -> %s (Reason: %s)", record.capacity_mode.value, mode.value, reason)
        return record
```

### 4. Flow Runner Integration Loop

When the playbook detects a `tired_depleted` or `shutdown_numb` state, the state machine executes this non-coercive transition:

```python
# Inside flow_runner.py turn handler
current_mode = store.get_current_capacity_mode()

if detected_state in ("tired_depleted", "shutdown_numb") and current_mode == CapacityMode.FULL:
    spoken_offer = (
        "Sounds like your system is running low on gas right now. "
        "Want to switch to Light Mode for the rest of the day?"
    )
    # Require explicit user assent before persisting
    if user_confirmed_yes:
        store.set_capacity_mode(CapacityMode.LIGHT, reason=f"User accepted offer on {detected_state}")
```

### Downstream System Impact

Once `store.set_capacity_mode()` commits the row, subsequent turns immediately inherit the updated setting:

* `VoiceAdapter`: Automatically applies the `1.25x` low-capacity multiplier, expanding VAD silence windows up to the `3500 ms` ceiling.
* `DialoguePolicy`: Suppresses complex prompt cards and truncates responses to single 1-sentence micro-prompts.
* `InterventionEngine`: Prioritizes restorative **Green Zone** rest or 2-minute **Nano-Actions** over standard work sprints.

💡 **Next Step:** We can wire this `store.py` persistence directly into the `turn_envelope` context loader so every check-in turn automatically reads the active capacity mode at boot!

---

## Part 4

Here is the complete implementation guide for wiring **Capacity Mode persistence**, building the **Avoidance Tracking queries**, and integrating `store.py` directly into the `turn_envelope` context loader at session boot.

### 1. Wiring `store.py` Persistence into `turn_envelope` Context Loader at Boot

To ensure every check-in turn automatically operates under the active capacity mode without requiring the user to re-state their energy state, the turn envelope loader queries `store.db` at initialization.

#### `turn_envelope.py` Context Loader Implementation

```python
"""
Get What You Want — Turn Envelope Context Loader
Boots turn state, pulling active capacity mode and historical context from store.db.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field
from store import DataStore, CapacityMode, CommitmentRow

class TurnAction(str, Enum):
    PROMPT_QUESTION = "PROMPT_QUESTION"
    ASSENT_COMMITMENT = "ASSENT_COMMITMENT"
    OFFER_MICRO_ACTION = "OFFER_MICRO_ACTION"
    OFFER_STEP_DOWN = "OFFER_STEP_DOWN"
    SILENT_STANDBY = "SILENT_STANDBY"

class TurnEnvelope(BaseModel):
    """Context state envelope passed to Voice Adapter and Dialogue Policy at boot."""
    session_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    checkin_slot: int = Field(..., ge=1, le=6)
  
    # Persisted Capacity State loaded from store.db
    capacity_mode: CapacityMode = CapacityMode.FULL
  
    # Active Action Context
    next_action: TurnAction = TurnAction.PROMPT_QUESTION
    active_question_id: Optional[str] = None
    active_commitment: Optional[CommitmentRow] = None
  
    # Computed Adaptive Parameters
    vad_silence_duration_ms: int = 2200
    allow_complex_cards: bool = True

class TurnEnvelopeLoader:
    """Factory that builds the TurnEnvelope for each turn execution."""

    def __init__(self, store: DataStore):
        self.store = store

    def load_envelope(self, session_id: str, checkin_slot: int, question_id: str) -> TurnEnvelope:
        # 1. Fetch active capacity mode persisted in store.db
        current_capacity = self.store.get_current_capacity_mode()

        # 2. Compute dynamic VAD silence window based on capacity mode
        if current_capacity == CapacityMode.FULL:
            vad_ms = 2200
            allow_cards = True
        elif current_capacity == CapacityMode.LIGHT:
            vad_ms = 2750  # 1.25x low-capacity expansion
            allow_cards = True
        elif current_capacity == CapacityMode.MINIMUM:
            vad_ms = 3500  # Ceiling buffer for high fatigue/brain fog
            allow_cards = False
        else:  # REST mode
            vad_ms = 3500
            allow_cards = False

        # 3. Construct state envelope
        return TurnEnvelope(
            session_id=session_id,
            checkin_slot=checkin_slot,
            active_question_id=question_id,
            capacity_mode=current_capacity,
            vad_silence_duration_ms=vad_ms,
            allow_complex_cards=allow_cards
        )
```

### 2. Capacity Mode Schema

The capacity state schema includes the Pydantic row model and the SQLite DDL for persisting capacity mode transitions.

#### Pydantic Schema (`store.py`)

```python
class CapacityMode(str, Enum):
    FULL = "FULL"         # 🟢 Full capacity: standard pacing & cards
    LIGHT = "LIGHT"       # 🟡 Moderate capacity: 1-tap approvals, 2750ms VAD
    MINIMUM = "MINIMUM"   # 🟠 High fatigue/fog: 1-tap cards only, 3500ms VAD
    REST = "REST"         # 🔴 Shutdown/Meltdown: zero demand, standby

class SystemCapacityStateRow(BaseModel):
    """Row contract for the persisted capacity state."""
    profile_id: str = "default_profile"
    capacity_mode: CapacityMode = CapacityMode.FULL
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    trigger_reason: str = Field(..., description="Explanation of transition (e.g., 'User accepted offer on tired_depleted')")
```

#### SQLite DDL (`store.py`)

```sql
CREATE TABLE IF NOT EXISTS system_capacity_state (
    profile_id TEXT PRIMARY KEY DEFAULT 'default_profile',
    capacity_mode TEXT NOT NULL DEFAULT 'FULL' CHECK(capacity_mode IN ('FULL', 'LIGHT', 'MINIMUM', 'REST')),
    updated_at TEXT NOT NULL,
    trigger_reason TEXT NOT NULL
);
```

### 3. Avoidance Tracker Database Queries

Avoidance tracking utilizes `store.db` to count drops per task type across a rolling 14-day window. This calculation runs silently in SQL, avoiding persistent overdue counters or public shame indicators.

#### Schema DDL (`store.py`)

```sql
CREATE TABLE IF NOT EXISTS task_avoidance_events (
    event_id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,
    commitment_id TEXT NOT NULL,
    task_type TEXT NOT NULL,
    action_taken TEXT NOT NULL CHECK(action_taken IN ('DROPPED', 'EXPIRED', 'MICRO_STEP_ACCEPTED', 'PARKED')),
    curiosity_prompt_shown INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY(commitment_id) REFERENCES commitments_ledger(commitment_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_avoidance_type_time ON task_avoidance_events(task_type, timestamp);
```

#### Deterministic Queries (`DataStore` in `store.py`)

```python
class DataStore:
    # ... existing store methods ...

    def log_avoidance_event(self, event_id: str, commitment_id: str, task_type: str, action_taken: str, curiosity_shown: bool = False) -> None:
        """Logs a commitment drop or step-down event for telemetry."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.engine._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO task_avoidance_events (
                    event_id, timestamp, commitment_id, task_type, action_taken, curiosity_prompt_shown
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (event_id, now_iso, commitment_id, task_type, action_taken, 1 if curiosity_shown else 0)
            )
            conn.commit()

    def get_rolling_task_drops(self, task_type: str, rolling_days: int = 14) -> int:
        """
        Calculates total drops for a specific task type over rolling N days.
        Used to evaluate the 3-drop threshold before scheduling a curiosity question.
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(days=rolling_days)).isoformat()
        with self.engine._get_connection() as conn:
            res = conn.execute(
                """
                SELECT COUNT(*) as drop_count
                FROM task_avoidance_events
                WHERE task_type = ?
                  AND action_taken IN ('DROPPED', 'EXPIRED')
                  AND timestamp >= ?
                """,
                (task_type, cutoff)
            ).fetchone()
            return res["drop_count"] if res else 0

    def check_avoidance_pattern_eligibility(self, task_type: str, min_drops: int = 3, cooldown_days: int = 7) -> bool:
        """
        Evaluates whether a task type meets pattern criteria:
        1. >= min_drops in last 14 days.
        2. No curiosity question asked for this task type in the last 7 days (nagging protection).
        """
        drops = self.get_rolling_task_drops(task_type, rolling_days=14)
        if drops < min_drops:
            return False

        cooldown_cutoff = (datetime.now(timezone.utc) - timedelta(days=cooldown_days)).isoformat()
        with self.engine._get_connection() as conn:
            recent_ask = conn.execute(
                """
                SELECT COUNT(*) as ask_count
                FROM task_avoidance_events
                WHERE task_type = ?
                  AND curiosity_prompt_shown = 1
                  AND timestamp >= ?
                """,
                (task_type, cooldown_cutoff)
            ).fetchone()
          
            return (recent_ask["ask_count"] == 0) if recent_ask else True
```

### 4. Handling Capacity Persistence in `store.py` & Flow Handler

Capacity state changes are triggered only after explicit user confirmation (e.g., saying *"Yes"* or tapping `[ Switch to Light Mode ]`), respecting autonomy and Pathological Demand Avoidance (PDA) requirements.

#### `store.py` API Gateway

```python
class DataStore:
    # ... existing methods ...

    def get_current_capacity_mode(self) -> CapacityMode:
        """Reads persisted capacity mode from store.db. Defaults to FULL."""
        with self.engine._get_connection() as conn:
            row = conn.execute(
                "SELECT capacity_mode FROM system_capacity_state WHERE profile_id = 'default_profile'"
            ).fetchone()
            if row:
                return CapacityMode(row["capacity_mode"])
            return CapacityMode.FULL

    def set_capacity_mode(self, mode: CapacityMode, reason: str) -> SystemCapacityStateRow:
        """Persists confirmed capacity transition using atomic UPSERT."""
        now = datetime.now(timezone.utc)
        record = SystemCapacityStateRow(
            profile_id="default_profile",
            capacity_mode=mode,
            updated_at=now,
            trigger_reason=reason
        )
      
        with self.engine._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO system_capacity_state (profile_id, capacity_mode, updated_at, trigger_reason)
                VALUES ('default_profile', ?, ?, ?)
                ON CONFLICT(profile_id) DO UPDATE SET
                    capacity_mode = excluded.capacity_mode,
                    updated_at = excluded.updated_at,
                    trigger_reason = excluded.trigger_reason
                """,
                (record.capacity_mode.value, record.updated_at.isoformat(), record.trigger_reason)
            )
            conn.commit()
          
        return record
```

#### Flow Handler Assent Loop (`flow_runner.py`)

```python
# Inside turn execution logic
def handle_playbook_detection(detected_state: str, confidence: float, user_assented: bool, store: DataStore):
    current_mode = store.get_current_capacity_mode()

    # Step-down offer trigger on fatigue/shutdown detection
    if detected_state in ("tired_depleted", "shutdown_numb") and current_mode == CapacityMode.FULL:
        if not user_assented:
            # Stage spoken offer for the dialogue policy turn
            return TurnEnvelope(
                next_action=TurnAction.OFFER_STEP_DOWN,
                capacity_mode=current_mode
            )
        else:
            # User confirmed step-down assent ("Yes, switch to Light Mode")
            new_record = store.set_capacity_mode(
                mode=CapacityMode.LIGHT,
                reason=f"User confirmed step-down offer following state: {detected_state}"
            )
          
            # Immediately return envelope operating under updated LIGHT capacity mode
            return TurnEnvelope(
                capacity_mode=new_record.capacity_mode,
                vad_silence_duration_ms=2750,
                allow_complex_cards=True
            )
```

### System Summary

1. **At Boot:** `TurnEnvelopeLoader` reads `store.get_current_capacity_mode()` to initialize `vad_silence_duration_ms` and card rules before the voice adapter processes audio chunks.
2. **Avoidance Telemetry:** `get_rolling_task_drops()` queries `task_avoidance_events` for rolling 14-day counts, keeping streak counters and debt badges off the UI.
3. **Step-Down Assent:** `set_capacity_mode()` commits confirmed capacity changes to `store.db` via SQL `UPSERT`, persisting energy settings across app reboots.
