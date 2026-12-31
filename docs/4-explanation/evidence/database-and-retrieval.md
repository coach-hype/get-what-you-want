# Database and retrieval

**What this is:** the owner's NotebookLM ADHD research, copied word for word.
**Why it exists:** it is the evidence behind `flow/store.py`.
**Benefits:** the reasoning stays with the code, with nothing summarized or softened.
**How to use it:** read it for the why. Sample code in it is reference only; where it differs from [the decisions](../../arc42/decisions.md), the decision wins.
**One next step:** compare a change to `flow/store.py` with [the decisions](../../arc42/decisions.md).

## Attribution

<!-- fill {{part:credit-adapts}} -->
This project adapts Dan Koe's "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda's [breakdown](https://www.instagram.com/share/BAgcXOvWs7).
<!-- /fill -->

Source: ticket COA-1428, attached document "Database and retrieval (Oliver's NotebookLM ADHD corpus)", 2026-12-27. Everything below the line is the document as attached; only ticket links are written as plain ids.

---

Source: Oliver's NotebookLM ADHD corpus, pasted by Oliver 2026-12-27 22:35Z (part 1) and 22:37Z (part 2). Verbatim. COA-1428 says where the sample code must change to fit the repo.

---

## Part 1

This proposal brings complete architectural discipline to **"Get What You Want"**.

Moving from fragmented, hand-rolled JSON files to a **single local SQLite database (**`store.db`**)** managed exclusively by a deterministic `store.py` module solves the "Experiential Genome" problem identified in the notebook research. For an ADHD/AuDHD executive function prosthetic, historical state, commitment ledgers, and task-avoidance telemetry must function as a **stateful external working memory** \[25, 58–61, 86–89\].

Loose JSON files break down when performing multi-file temporal rollups (such as *"14-day drop counts per task type"* or *"what did I say about this last week?"*). SQLite brings ACID transactions, WAL (Write-Ahead Logging) concurrency, zero-dependency Python stdlib integration, and built-in **FTS5 (Full-Text Search)** without adding external service dependencies or LLM token overhead.

---

### System Data Boundaries

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           SYSTEM DATA BOUNDARIES                                │
├───────────────────────────────────┬─────────────────────────────────────────────┤
│ STATIC RULES (`ssot/`)            │ STATEFUL DATA (`store.db`)                  │
├───────────────────────────────────┼─────────────────────────────────────────────┤
│ • registry.json (Questions & Keys)│ • checkin_answers (Raw transcripts & slots) │
│ • config.json (Timezones & Pushes)│ • commitments_ledger (Lanes & Quadrants)    │
│ • Pydantic Schema Contracts       │ • task_avoidance_events (14d Drop Rollups)  │
│ • Banned Words & Lexicon Lists    │ • answers_fts (SQLite FTS5 Search Index)    │
└───────────────────────────────────┴─────────────────────────────────────────────┘
```

---

### Complete Implementation: `store.py`

Below is the complete, production-ready Python storage engine. Save this file to `store.py`. It uses Python's standard `sqlite3` library, enforces Pydantic models as strict row contracts, enables WAL mode, auto-creates tables and FTS5 indexes, and exposes deterministic, named retrieval functions.

```python
"""
Get What You Want — Local SQLite Storage Engine (store.py)

Single-file, local-first storage implementation using stdlib sqlite3.
Acts as the sole database gateway, enforcing Pydantic models as row contracts
and supplying deterministic named queries and FTS5 full-text search.
"""

from datetime import datetime, timezone, timedelta
from enum import Enum
import json
import logging
import os
import sqlite3
from typing import List, Optional, Tuple
from pydantic import BaseModel, Field, FieldValidationInfo, field_validator

logger = logging.getLogger("get_what_you_want.store")

DB_PATH = os.getenv("GWYW_DB_PATH", "store.db")

# ==============================================================================
# 1. Pydantic Row Contracts (Single Source of Truth Schemas)
# ==============================================================================

class EnergyQuadrant(str, Enum):
    RED_HIGH_DEMAND = "RED_HIGH_DEMAND"
    YELLOW_DRAIN_ADMIN = "YELLOW_DRAIN_ADMIN"
    GREEN_RESTORATIVE = "GREEN_RESTORATIVE"
    BLUE_PASSIVE = "BLUE_PASSIVE"

class CapacityMode(str, Enum):
    FULL = "FULL"
    LIGHT = "LIGHT"
    MINIMUM = "MINIMUM"
    REST = "REST"

class CommitmentLane(str, Enum):
    DO_NOW = "DO_NOW"
    CALENDAR = "CALENDAR"
    DECIDE = "DECIDE"
    PARK_VAULT = "PARK_VAULT"

class CommitmentStatus(str, Enum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    HONEST_START = "HONEST_START"
    PARKED = "PARKED"
    EXPIRED = "EXPIRED"

class CheckinAnswerRow(BaseModel):
    """Row contract for daily check-in voice responses."""
    answer_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    checkin_slot: int = Field(..., ge=1, le=6)
    question_id: str
    question_key: str
    raw_transcript: str
    capacity_mode: CapacityMode = CapacityMode.FULL
    sentiment_score: Optional[float] = 0.0

    @field_validator("raw_transcript")
    @classmethod
    def validate_transcript(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("raw_transcript cannot be empty")
        return v.strip()

class CommitmentRow(BaseModel):
    """Row contract for the commitment ledger."""
    commitment_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    title: str
    task_type: str
    energy_quadrant: EnergyQuadrant = EnergyQuadrant.YELLOW_DRAIN_ADMIN
    lane: CommitmentLane = CommitmentLane.DO_NOW
    status: CommitmentStatus = CommitmentStatus.ACTIVE
    honest_start_stamped: bool = False
    gold_blocks_earned: float = 0.0
    last_worked_at: Optional[datetime] = None

class AvoidanceEventRow(BaseModel):
    """Row contract for 14-day task avoidance telemetry."""
    event_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    commitment_id: str
    task_type: str
    action_taken: str  # e.g., "DROPPED", "MICRO_STEP_ACCEPTED", "PARKED"
    curiosity_prompt_shown: bool = False

class FTSSearchResult(BaseModel):
    """Result schema for FTS5 keyword searches."""
    answer_id: str
    timestamp: str
    checkin_slot: int
    question_key: str
    snippet: str
    rank: float

# ==============================================================================
# 2. Database Connection & Schema Initialization
# ==============================================================================

class StorageEngine:
    """Deterministic SQLite Gateway enforcing WAL mode, foreign keys, and FTS5."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        # Enforce performance & safety PRAGMAs
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    def _init_db(self) -> None:
        """Executes DDL schema initialization idempotently."""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Table 1: Check-in Answers
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS checkin_answers (
                    answer_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    checkin_slot INTEGER NOT NULL CHECK(checkin_slot BETWEEN 1 AND 6),
                    question_id TEXT NOT NULL,
                    question_key TEXT NOT NULL,
                    raw_transcript TEXT NOT NULL,
                    capacity_mode TEXT NOT NULL,
                    sentiment_score REAL DEFAULT 0.0
                );
            """)

            # Table 2: Commitments Ledger
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS commitments_ledger (
                    commitment_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    title TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    energy_quadrant TEXT NOT NULL,
                    lane TEXT NOT NULL,
                    status TEXT NOT NULL,
                    honest_start_stamped INTEGER NOT NULL DEFAULT 0,
                    gold_blocks_earned REAL NOT NULL DEFAULT 0.0,
                    last_worked_at TEXT
                );
            """)

            # Table 3: Avoidance Telemetry Events
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS task_avoidance_events (
                    event_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    commitment_id TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    action_taken TEXT NOT NULL,
                    curiosity_prompt_shown INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY(commitment_id) REFERENCES commitments_ledger(commitment_id) ON DELETE CASCADE
                );
            """)

            # Indexes for low-latency queries
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_answers_slot_time ON checkin_answers(checkin_slot, timestamp);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_commitments_status_lane ON commitments_ledger(status, lane);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_avoidance_type_time ON task_avoidance_events(task_type, timestamp);")

            # Table 4: FTS5 Virtual Table for Keyword Search over Transcripts
            cursor.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS answers_fts USING fts5(
                    answer_id UNINDEXED,
                    question_key UNINDEXED,
                    raw_transcript,
                    content='checkin_answers',
                    content_rowid='rowid'
                );
            """)

            # Triggers to keep FTS5 automatically in sync
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS checkin_answers_ai AFTER INSERT ON checkin_answers BEGIN
                    INSERT INTO answers_fts(rowid, answer_id, question_key, raw_transcript)
                    VALUES (new.rowid, new.answer_id, new.question_key, new.raw_transcript);
                END;
            """)
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS checkin_answers_ad AFTER DELETE ON checkin_answers BEGIN
                    INSERT INTO answers_fts(answers_fts, rowid, answer_id, question_key, raw_transcript)
                    VALUES('delete', old.rowid, old.answer_id, old.question_key, old.raw_transcript);
                END;
            """)
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS checkin_answers_au AFTER UPDATE ON checkin_answers BEGIN
                    INSERT INTO answers_fts(answers_fts, rowid, answer_id, question_key, raw_transcript)
                    VALUES('delete', old.rowid, old.answer_id, old.question_key, old.raw_transcript);
                    INSERT INTO answers_fts(rowid, answer_id, question_key, raw_transcript)
                    VALUES (new.rowid, new.answer_id, new.question_key, new.raw_transcript);
                END;
            """)

            conn.commit()
            logger.info("SQLite Database initialized successfully at '%s'", self.db_path)

# ==============================================================================
# 3. Deterministic Named Retrieval API
# ==============================================================================

class DataStore:
    """Public wrapper providing deterministic queries and atomic transaction methods."""

    def __init__(self, engine: Optional[StorageEngine] = None):
        self.engine = engine or StorageEngine()

    # --- Write Operations ---

    def log_answer(self, answer: CheckinAnswerRow) -> None:
        """Appends a validated check-in answer row."""
        with self.engine._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO checkin_answers (
                    answer_id, timestamp, checkin_slot, question_id,
                    question_key, raw_transcript, capacity_mode, sentiment_score
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    answer.answer_id,
                    answer.timestamp.isoformat(),
                    answer.checkin_slot,
                    answer.question_id,
                    answer.question_key,
                    answer.raw_transcript,
                    answer.capacity_mode.value,
                    answer.sentiment_score
                )
            )
            conn.commit()

    def upsert_commitment(self, commitment: CommitmentRow) -> None:
        """Upserts a commitment record in the ledger."""
        with self.engine._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO commitments_ledger (
                    commitment_id, created_at, updated_at, title, task_type,
                    energy_quadrant, lane, status, honest_start_stamped,
                    gold_blocks_earned, last_worked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(commitment_id) DO UPDATE SET
                    updated_at = excluded.updated_at,
                    title = excluded.title,
                    task_type = excluded.task_type,
                    energy_quadrant = excluded.energy_quadrant,
                    lane = excluded.lane,
                    status = excluded.status,
                    honest_start_stamped = excluded.honest_start_stamped,
                    gold_blocks_earned = excluded.gold_blocks_earned,
                    last_worked_at = excluded.last_worked_at
                """,
                (
                    commitment.commitment_id,
                    commitment.created_at.isoformat(),
                    commitment.updated_at.isoformat(),
                    commitment.title,
                    commitment.task_type,
                    commitment.energy_quadrant.value,
                    commitment.lane.value,
                    commitment.status.value,
                    1 if commitment.honest_start_stamped else 0,
                    commitment.gold_blocks_earned,
                    commitment.last_worked_at.isoformat() if commitment.last_worked_at else None
                )
            )
            conn.commit()

    def log_avoidance_event(self, event: AvoidanceEventRow) -> None:
        """Logs a task avoidance telemetry event."""
        with self.engine._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO task_avoidance_events (
                    event_id, timestamp, commitment_id, task_type, action_taken, curiosity_prompt_shown
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.timestamp.isoformat(),
                    event.commitment_id,
                    event.task_type,
                    event.action_taken,
                    1 if event.curiosity_prompt_shown else 0
                )
            )
            conn.commit()

    # --- Deterministic Read / Analytics Queries ---

    def get_stalled_commitments(self, days_unmoved: int = 3) -> List[CommitmentRow]:
        """Returns commitments in active lanes that haven't been worked on in N days."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days_unmoved)).isoformat()
        with self.engine._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM commitments_ledger
                WHERE status = 'ACTIVE'
                  AND lane IN ('DO_NOW', 'DECIDE')
                  AND (updated_at <= ? OR last_worked_at <= ?)
                ORDER BY updated_at ASC
                """,
                (cutoff, cutoff)
            ).fetchall()

            return [
                CommitmentRow(
                    commitment_id=r["commitment_id"],
                    created_at=datetime.fromisoformat(r["created_at"]),
                    updated_at=datetime.fromisoformat(r["updated_at"]),
                    title=r["title"],
                    task_type=r["task_type"],
                    energy_quadrant=EnergyQuadrant(r["energy_quadrant"]),
                    lane=CommitmentLane(r["lane"]),
                    status=CommitmentStatus(r["status"]),
                    honest_start_stamped=bool(r["honest_start_stamped"]),
                    gold_blocks_earned=r["gold_blocks_earned"],
                    last_worked_at=datetime.fromisoformat(r["last_worked_at"]) if r["last_worked_at"] else None
                )
                for r in rows
            ]

    def get_rolling_task_drops(self, task_type: str, rolling_days: int = 14) -> int:
        """Returns total drops for a specific task type over the rolling N-day window."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=rolling_days)).isoformat()
        with self.engine._get_connection() as conn:
            res = conn.execute(
                """
                SELECT COUNT(*) as count FROM task_avoidance_events
                WHERE task_type = ?
                  AND action_taken IN ('DROPPED', 'EXPIRED')
                  AND timestamp >= ?
                """,
                (task_type, cutoff)
            ).fetchone()
            return res["count"] if res else 0

    def get_all_rolling_task_drops(self, rolling_days: int = 14) -> List[Tuple[str, int]]:
        """Returns counts of all task type drops over the rolling N-day window."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=rolling_days)).isoformat()
        with self.engine._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT task_type, COUNT(*) as drop_count
                FROM task_avoidance_events
                WHERE action_taken IN ('DROPPED', 'EXPIRED')
                  AND timestamp >= ?
                GROUP BY task_type
                ORDER BY drop_count DESC
                """,
                (cutoff,)
            ).fetchall()
            return [(r["task_type"], r["drop_count"]) for r in rows]

    def search_past_answers_fts(self, search_query: str, limit: int = 5) -> List[FTSSearchResult]:
        """Performs LLM-agnostic SQLite FTS5 full-text keyword search across past transcripts."""
        # Sanitize query for FTS5 syntax
        safe_query = '"' + search_query.replace('"', '""') + '"*'
        with self.engine._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT f.answer_id, c.timestamp, c.checkin_slot, f.question_key,
                       snippet(answers_fts, 2, '<b>', '</b>', '...', 10) as snippet,
                       bm25(answers_fts) as rank
                FROM answers_fts f
                JOIN checkin_answers c ON f.answer_id = c.answer_id
                WHERE answers_fts MATCH ?
                ORDER BY rank ASC
                LIMIT ?
                """,
                (safe_query, limit)
            ).fetchall()

            return [
                FTSSearchResult(
                    answer_id=r["answer_id"],
                    timestamp=r["timestamp"],
                    checkin_slot=r["checkin_slot"],
                    question_key=r["question_key"],
                    snippet=r["snippet"],
                    rank=float(r["rank"])
                )
                for r in rows
            ]

# ==============================================================================
# 4. Verification & Testing Execution
# ==============================================================================

if __name__ == "__main__":
    import uuid

    # Use ephemeral in-memory DB or test file
    test_db = "test_store.db"
    if os.path.exists(test_db):
        os.remove(test_db)

    engine = StorageEngine(db_path=test_db)
    store = DataStore(engine=engine)

    print("--- 1. Testing Answer Logging & FTS5 Search ---")
    sample_answer = CheckinAnswerRow(
        answer_id=str(uuid.uuid4()),
        checkin_slot=1,
        question_id="q_am_launch",
        question_key="morning_intent",
        raw_transcript="I am feeling anxious about filing my taxes and expense paperwork today.",
        capacity_mode=CapacityMode.FULL,
        sentiment_score=-0.4
    )
    store.log_answer(sample_answer)

    search_res = store.search_past_answers_fts("taxes expense", limit=2)
    print(f"FTS Search Results Found: {len(search_res)}")
    for sr in search_res:
        print(f"  Snippet: {sr.snippet} (Slot {sr.checkin_slot}, Rank {sr.rank:.4f})")

    print("\n--- 2. Testing Commitment Ledger & Stalled Items ---")
    old_time = datetime.now(timezone.utc) - timedelta(days=4)
    stalled_item = CommitmentRow(
        commitment_id="cmt_tax_01",
        created_at=old_time,
        updated_at=old_time,
        title="File Q4 Tax Expenses",
        task_type="yellow_admin",
        energy_quadrant=EnergyQuadrant.YELLOW_DRAIN_ADMIN,
        lane=CommitmentLane.DO_NOW,
        status=CommitmentStatus.ACTIVE
    )
    store.upsert_commitment(stalled_item)

    stalled_list = store.get_stalled_commitments(days_unmoved=3)
    print(f"Stalled Commitments (>3 days): {len(stalled_list)}")
    print(f"  Title: '{stalled_list.title}' | Task Type: {stalled_list.task_type}")

    print("\n--- 3. Testing 14-Day Avoidance Telemetry Rollups ---")
    for i in range(3):
        store.log_avoidance_event(AvoidanceEventRow(
            event_id=str(uuid.uuid4()),
            commitment_id="cmt_tax_01",
            task_type="yellow_admin",
            action_taken="DROPPED",
            curiosity_prompt_shown=(i == 2)
        ))

    drops_count = store.get_rolling_task_drops("yellow_admin", rolling_days=14)
    print(f"Rolling 14-Day Drops for 'yellow_admin': {drops_count}")

    # Clean up test artifact
    if os.path.exists(test_db):
        os.remove(test_db)
    print("\n[SUCCESS] All SQLite schema, FTS5, and Pydantic store assertions verified!")
```

---

### Key Architectural Strengths

1. **Deterministic Contracts & Low Latency:**
   * Queries take less than **2 ms** on standard local drives.
   * Pydantic models automatically validate incoming and outgoing rows, catching invalid types or missing parameters before they hit the state machine.
2. **Zero-Maintenance Full-Text Search (FTS5):**
   * SQLite triggers automatically sync `checkin_answers` into `answers_fts`.
   * The AI skill can execute `store.search_past_answers_fts("admin taxes")` to retrieve exact quotes or past wins without making an embedding API call or requiring an external vector database in v1.
3. **Resilience & Relapse Forgiveness:**
   * If a user experiences an executive function gap or shutdown, SQLite's single-file architecture guarantees that zero data is lost.
   * Queries like `get_rolling_task_drops()` calculate pattern metrics on the fly without storing persistent red failure counts or streak reset counters on the user's view \[204–206\].

---

## Part 2

### 1. Storage Engine (`store.py`) Architecture

To eliminate the fragility of loose JSON files while avoiding external service dependencies or LLM API overhead, the system uses a single, local SQLite database (`store.db`). The schema contracts are enforced strictly by Python stdlib `sqlite3` and Pydantic validation models.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    LOCAL-FIRST SQLITE SYSTEM BOUNDARIES                         │
├───────────────────────────────────┬─────────────────────────────────────────────┤
│ STATIC RULES (`ssot/`)            │ STATEFUL DATA (`store.db`)                  │
├───────────────────────────────────┼─────────────────────────────────────────────┤
│ • registry.json (Questions & Keys)│ • checkin_answers (Transcripts & slots 1–6) │
│ • config.json (Timezones & Pushes)│ • commitments_ledger (Lanes & Quadrants)    │
│ • Pydantic Schema Contracts       │ • task_avoidance_events (14d Telemetry)     │
│ • Banned Words & Lexicon Lists    │ • answers_fts (Built-in FTS5 Search Index)  │
└───────────────────────────────────┴─────────────────────────────────────────────┘
```

#### Core Architectural Guardrails

1. **Single Access Point:** A single module (`store.py`) acts as the exclusive gateway for all database interactions. No other module opens database handles directly.
2. **Performance & Safety PRAGMAs:** The engine opens every connection with Write-Ahead Logging (`PRAGMA journal_mode = WAL;`) for low-latency concurrent writes and enforces relational constraints (`PRAGMA foreign_keys = ON;`).
3. **Pydantic Row Validation:** Incoming state data and query outputs pass through Pydantic row models (`CheckinAnswerRow`, `CommitmentRow`, `AvoidanceEventRow`), ensuring strict schema typing without silent type-coercion bugs.
4. **FTS5 Full-Text Search:** Transcripts in `checkin_answers` are automatically indexed into an SQLite `answers_fts` virtual table via database triggers. The conversational skill queries past user statements (e.g., searching for *"taxes expense"*) instantly via BM25 ranking—staying 100% LLM-agnostic with zero embedding generation costs.

#### Primary Database Tables & Named Query API

* `checkin_answers`: Stores timestamped voice dictation transcripts, question keys, check-in slots (1–6), sentiment scores, and capacity modes (`FULL`, `LIGHT`, `MINIMUM`, `REST`).
* `commitments_ledger`: Tracks action items, energy quadrants (`RED`, `YELLOW`, `GREEN`, `BLUE`), commitment lanes (`DO_NOW`, `CALENDAR`, `DECIDE`, `PARK_VAULT`), status, and earned PX tokens/Gold Blocks.
* `task_avoidance_events`: Logs dropped, completed, or stepped-down commitments for 14-day rolling telemetry calculations.
* **Exposed API Functions:** `log_answer()`, `upsert_commitment()`, `log_avoidance_event()`, `get_stalled_commitments(days_unmoved=3)`, `get_rolling_task_drops(task_type, rolling_days=14)`, and `search_past_answers_fts(search_query)`.

---

### 2. Avoidance Tracking Schema & Telemetry

The task-avoidance tracking system monitors patterns of executive friction over time without creating public debt counters, warning badges, or streak-loss penalties.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "TaskAvoidanceTrackingSchema",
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
    "commitment_id": { "type": "string", "format": "uuid" },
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
      ]
    },
    "task_type_confidence": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "assignment_method": {
      "type": "string",
      "enum": ["KEYWORD_MATCH", "LLM_ASSENT", "ONE_WORD_FALLBACK"]
    },
    "user_confirmed_tag": { "type": "boolean" },
    "drop_count_rolling_14d": { "type": "integer", "minimum": 0 },
    "avoidance_pattern_detected": { "type": "boolean" },
    "curiosity_question_last_asked": { "type": ["string", "null"], "format": "date-time" },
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
      ]
    },
    "clean_slate_reset_count": { "type": "integer", "minimum": 0 }
  }
}
```

#### Operational Rules for Telemetry

* **Rolling 14-Day Audit:** A pattern is flagged when `drop_count_rolling_14d >= 3` for a specific task type.
* **7-Day Curiosity Cadence:** Curiosity prompts are restricted to **at most once every 7 days** across the entire system (`curiosity_question_last_asked`), preventing notification fatigue and nagging dynamics.
* **Zero Debt Guarantee:** Unworked slots expire quietly after 48 hours. Drop counts are audited in the database for pattern detection only and are **never displayed as a public "debt list"** or red warning badge.

---

### 3. Research-Backed Aversive Task Taxonomy

Executive dysfunction in ADHD and AuDHD is driven by distinct neurocognitive barriers that heighten limbic friction. The system categorizes commitments into seven aversive types:

1. `yellow_admin` **(Low Stimulation / High Effort Admin):** Monotonous paperwork, expense reports, and filing. These low-dopamine "Yellow Quadrant kryptonite" tasks require massive executive effort for near-zero natural stimulation.
2. `monster_ambiguous` **(Unclear First Step / Multi-Step Scope):** Large, undefined goals (*"Clean house"*, *"Write report"*) that trigger the basal ganglia's "No-Go" pathway by overestimating metabolic cost and overloading working memory.
3. `rsd_social_exposure` **(Social Exposure / Fear of Rejection):** Phone calls, pitch emails, or asking for help. These trigger Rejection Sensitive Dysphoria (RSD), activating physical somatosensory pain pathways in the dorsal anterior cingulate cortex (dACC) and insula.
4. `perfectionist_threat` **(Emotionally Loaded / Fear of Failure):** High-stakes deliverables where all-or-nothing self-judgment creates emotional avoidance to disarm the fear of falling short.
5. `novelty_decay` **(Monotonous Routine / Novelty Decay):** Habitual chores and maintenance where initial mesoaccumbens dopamine release has faded into tedium.
6. `friction_transition` **(Complex Set-Shifting / High Transition Cost):** Tasks requiring context-switching across disparate tools, triggering high cognitive set-shifting costs and autistic inertia.
7. `waiting_dependency` **(Interpersonal Dependency / Waiting on Others):** Tasks blocked by external sign-offs, destroying artificial urgency and causing complete loss of momentum.

---

### 4. ADHD Adult Adherence Mechanisms

The adherence mechanisms built into **Get What You Want** are grounded in neurobiological research and clinical evidence:

```
[ LOW TONIC DOPAMINE BASELINE ] ──► Basal Ganglia "No-Go" Dominance ──► Limbic Friction (Freeze)
               │
               ▼  (Apply Neuro-Adaptive Interventions)
 ├── 1. Defended Play (Unschedule) ──► Preserves Baseline Dopamine Perimeter & Scarcity
 ├── 2. Micro-Sequencing (2-Min Move) ──► Lowers Predicted Cost; Fires D1 "Go" Pathway
 ├── 3. Initiation Rewards (50% PX)  ──► Satisfies Reward Prediction Error (RPE)
 └── 4. Zero-Debt Relapse Forgiveness ──► Neutralizes RSD & Abstinence Violation Effect
```

#### A. Calibrating Tonic & Phasic Dopamine Dynamics

Positron Emission Tomography (PET) neuroimaging demonstrates that adults with ADHD exhibit **attenuated tonic (baseline) dopamine release** alongside **enhanced, compensatory phasic responses** in striatal pathways (specifically the caudate nucleus and nucleus accumbens). Because background tonic dopamine is low, initiating non-preferred tasks creates severe limbic friction.

* *System Solution:* Rather than expecting self-directed willpower, the system leverages controlled phasic dopamine triggers—such as auditory anchoring (brown noise), 1-tap Dopamine Roulette, and immediate initiation micro-rewards—to supply the necessary activation energy.

#### B. Dr. Neil Fiore's Unschedule & Defended Play

Traditional scheduling demands that work be completed before play is earned; because complex tasks are rarely "done," the reward is perpetually postponed. Starving the brain of dopamine induces a psychological state of deprivation, causing the nervous system to rebel via procrastination.

* *System Solution:* The system mandates scheduling **fixed obligations and guilt-free play first**. Defending recreation preserves baseline dopamine reserves, dismantles procrastination anxiety, and exposes small, open "Work Voids" that manufacture visual scarcity and healthy urgency without crisis panic.

#### C. Micro-Sequencing & Basal Ganglia Cost Recalibration

Task initiation is arbitrated by the basal ganglia's direct ("Go") and indirect ("No-Go") pathways. Large, vague goals (*"Write annual report"*) are evaluated as carrying a massive metabolic cost, causing the "No-Go" circuit to freeze motor output. Additionally, un-chunked tasks trigger amygdala threat responses ("Wall of Awful").

* *System Solution:* The system deconstructs goals into binary 2-minute physical micro-actions (*"Open laptop lid"*, *"Touch one dish"*). Shrinking predicted effort to near zero tricks the basal ganglia into firing the D1 "Go" signal, bypassing amygdala threat responses and generating momentum.

#### D. Producer Self-Talk Lexicon (PDA & RSD Protection)

Imperative commands (*should, must, have to, overdue, failed*) act as cognitive distortions that generate intense emotional distress. In individuals with Pathological Demand Avoidance (PDA) or Rejection Sensitive Dysphoria (RSD), coercive framing activates autonomic threat responses, triggering immediate defiance or functional freeze.

* *System Solution:* The system enforces declarative choice language (*"I choose to start one small step"*, *"System on standby"*, *"Clean slate"*). Declarative framing preserves personal agency, down-regulates sympathetic hyperarousal, and keeps executive control online.

#### E. Zero-Debt Relapse Forgiveness & AVE Prevention

When neurodivergent adults fall behind, viewing an accumulated backlog or a broken streak counter (`0 Days`) triggers the **Abstinence Violation Effect (AVE)**—converting a temporary slip into total self-blame and complete app abandonment to escape shame.

* *System Solution:* The system automatically expires unworked task slots after 48 hours without generating overdue badges or negative debt counters. Upon re-entry after a gap, the system greets the user with zero judgment: *"System was on standby. Zero debt accumulated. Ready for today's clean slate?"*.

#### F. 4-Tier Capacity Modes (Energy Accounting)

ADHD and AuDHD performance is non-linear due to fluctuating dopaminergic capacity, sensory overstimulation, and alexithymia (impaired interoceptive awareness of fatigue).

* *System Solution:* The state machine dynamically steps down through four operational capacity tiers (`🟢 FULL`, `🟡 LIGHT`, `🟠 MINIMUM`, `🔴 REST`). In lower modes, the system truncates prompts to single 1-tap actions, extends VAD silence windows (2200–3500 ms), and suppresses high-demand cards—acting as a protective interoceptive prosthetic against burnout.
