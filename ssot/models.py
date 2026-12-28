"""Pydantic models that define the shape of both SSOT data files.

What this is: one frozen, extra-forbid, strict model per section of
ssot/registry.json (RegistryModel) and ssot/config.example.json (ConfigModel).
Why it exists: an unknown key, a wrong type, or a bad time must fail when the
file is loaded, never drift silently into a conversation.
Benefits: every value has one declared home, and any growth shows up as a
diff in ssot/schema/.
How to use: add a field here, add its value to the JSON file, then run
python3 -m ssot.export_schema. Read values only through ssot/loader.py.
Next step: run python3 -m unittest tests.test_ssot_spine -v after any change.
"""
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

CLOCK_PATTERN = r"([01]\d|2[0-3]):[0-5]\d"

Text = Annotated[str, StringConstraints(min_length=1)]
ClockTime = Annotated[str, StringConstraints(pattern=rf"^{CLOCK_PATTERN}$")]
MorningTime = Annotated[
    str, StringConstraints(pattern=rf"^(first_thing|{CLOCK_PATTERN})$")
]
Url = Annotated[str, StringConstraints(pattern=r"^https://\S+$")]
PositiveInt = Annotated[int, Field(gt=0)]
PositiveNumber = Annotated[float, Field(gt=0)]


def _known_timezone(value: str) -> str:
    """Accept only an IANA name the zone database knows."""
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"{value!r} is not a known IANA timezone") from exc
    return value


TimezoneName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
    AfterValidator(_known_timezone),
]


class SsotModel(BaseModel):
    """Shared rules: no unknown keys, no edits after load, no type coercion."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


# ---------------------------------------------------------------- registry


class RegistryAbout(SsotModel):
    """Header text of ssot/registry.json."""

    attribution: Text
    how_to_use: Text
    next_step: Text
    portable: Text
    what_this_is: Text
    why_it_exists: Text
    version_note: Text
    slots: Text
    schedule: Text


class ApprovedPhaseTotals(SsotModel):
    """Approved question count for each phase."""

    morning_excavation: PositiveInt
    daytime: PositiveInt
    night_before: PositiveInt
    evening_synthesis: PositiveInt


class ApprovedTotals(SsotModel):
    """Counts the derived registry totals must match."""

    questions: PositiveInt
    phases: ApprovedPhaseTotals
    slot_questions: PositiveInt
    slots: PositiveInt
    slot_min_total: PositiveInt
    slot_max_total: PositiveInt


class Slot(SsotModel):
    """One required part of a multi-part question."""

    name: Text
    label: Text
    min: PositiveInt
    max: PositiveInt

    @model_validator(mode="after")
    def _min_not_above_max(self) -> "Slot":
        if self.min > self.max:
            raise ValueError(f"slot {self.name!r} has min above max")
        return self


class Question(SsotModel):
    """One question in its exact wording."""

    id: Text
    key: Text
    question: Text
    slots: tuple[Slot, ...] = ()


class Phase(SsotModel):
    """One ordered group of questions."""

    label: Text
    phase: Text
    questions: tuple[Question, ...]


class RegistryModel(SsotModel):
    """ssot/registry.json: question wording, ids, keys, slots, and order."""

    about: RegistryAbout = Field(alias="_about")
    registry_version: Text
    approved_totals: ApprovedTotals
    phases: Annotated[tuple[Phase, ...], Field(min_length=1)]
    version: Text

    @model_validator(mode="after")
    def _unique_ids_and_keys(self) -> "RegistryModel":
        questions = [q for phase in self.phases for q in phase.questions]
        for field in ("id", "key"):
            seen = set()
            for question in questions:
                value = getattr(question, field)
                if value in seen:
                    raise ValueError(f"question {field} {value!r} is repeated")
                seen.add(value)
        return self


# ------------------------------------------------------------------ config


class ConfigAbout(SsotModel):
    """Header text of ssot/config.example.json."""

    how_to_use: Text
    known_limit: Text
    next_step: Text
    what_this_is: Text
    why_it_exists: Text


class Logging(SsotModel):
    """How answers are recorded."""

    dropbox_state_patch: Text
    model: Text
    sole_source_of_truth: Text
    space_mirror: Text


class Paths(SsotModel):
    """Folders and the Python command on the person's machine."""

    answers_dir: Text
    python: Text
    skill_dir: Text


class Person(SsotModel):
    """Who the flow is for, and the assistant that hosts it."""

    host: Text
    name: Text


class CheckIn(SsotModel):
    """A daytime time that also names the question it belongs to."""

    key: Text | None = None
    time: ClockTime


class Schedule(SsotModel):
    """When each phase happens."""

    daytime_check_ins: tuple[ClockTime | CheckIn, ...] | dict[str, ClockTime]
    evening_synthesis_after: ClockTime
    morning_excavation: MorningTime | None = "first_thing"
    night_before: ClockTime


class Space(SsotModel):
    """The optional Space mirror."""

    mirror_optional_may_lag: bool
    slug: Text


TurnType = Literal["reflection", "check_in", "assent", "repair"]


class TurnTypeByPhase(SsotModel):
    """The kind of turn each registry phase asks for."""

    morning_excavation: TurnType
    daytime: TurnType
    night_before: TurnType
    evening_synthesis: TurnType


class Endpointing(SsotModel):
    """How long a silence lasts before a spoken turn counts as finished."""

    base_ms: PositiveInt
    min_ms: PositiveInt
    max_ms: PositiveInt
    reflection_multiplier: PositiveNumber
    low_capacity_multiplier: PositiveNumber
    assent_multiplier: PositiveNumber
    dysfluency_extension_ms: PositiveInt
    turn_type_by_phase: TurnTypeByPhase

    @model_validator(mode="after")
    def _base_inside_bounds(self) -> "Endpointing":
        if not self.min_ms <= self.base_ms <= self.max_ms:
            raise ValueError("needs min_ms <= base_ms <= max_ms")
        return self


class Wording(SsotModel):
    """Fixed phrases the framework says around a question."""

    spoken_lead_in: Text
    place_unchanged: Text
    provenance: Text


class StructuredField(SsotModel):
    """A question slot whose fragments are always commitments."""

    key: Text
    slot: Text


class Commitments(SsotModel):
    """How action items are found, filed, and noticed when they stall."""

    action_marker: Text
    structured_fields: Annotated[tuple[StructuredField, ...], Field(min_length=1)]
    lanes: Annotated[tuple[Text, ...], Field(min_length=1)]
    commitment_stall_days: PositiveInt
    assent_prompt: Annotated[str, StringConstraints(pattern=r"\{item\}")]


class Product(SsotModel):
    """One product named in the public on-ramp."""

    name: Text
    url: Url


class Walkthrough(SsotModel):
    """One small real problem solved by setting up one product."""

    product: Text
    problem: Text
    steps: Annotated[tuple[Text, ...], Field(min_length=1)]


class Launch(SsotModel):
    """Approved public copy and links."""

    technical_statement: Text
    plain_statement: Text
    origin_hook: Text
    coach_hype_url: Url
    products: Annotated[tuple[Product, ...], Field(min_length=1)]
    on_ramp: Text | None = None
    walkthroughs: tuple[Walkthrough, ...] = ()


class StoreQueries(SsotModel):
    """Default windows and limits for the store's named queries."""

    recent_answers_days: PositiveInt
    answers_for_question_days: PositiveInt
    search_answers_limit: PositiveInt
    search_answers_max_limit: PositiveInt

    @model_validator(mode="after")
    def _default_inside_max(self) -> "StoreQueries":
        if self.search_answers_limit > self.search_answers_max_limit:
            raise ValueError("search_answers_limit is above search_answers_max_limit")
        return self


class Store(SsotModel):
    """The local database that sits beside the answers files."""

    file_name: Annotated[str, StringConstraints(pattern=r"^[\w-]+\.db$")]
    queries: StoreQueries


class ConfigModel(SsotModel):
    """ssot/config.example.json, or a person's own config.json."""

    about: ConfigAbout = Field(alias="_about")
    bundle_version: Text
    logging: Logging
    paths: Paths
    person: Person
    schedule: Schedule
    space: Space
    timezone: TimezoneName
    timezone_label: Text | None = None
    endpointing: Endpointing
    wording: Wording
    commitments: Commitments
    launch: Launch
    store: Store


# -------------------------------------------------------------- store rows
# Shapes of rows in the local database. store.py validates every row it
# writes and reads with these. They hold no shared values.

IsoDate = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class CheckinAnswerRow(SsotModel):
    """One logged answer, copied from an answers file for search."""

    date: IsoDate
    block_index: PositiveInt
    question_id: Text
    key: Text
    late: bool
    answer: str
    answer_sha256: Sha256


class CommitmentRow(SsotModel):
    """One commitment on the ledger, with provenance to its check-in."""

    id: Text
    date: IsoDate
    question_id: Text
    key: Text
    block_index: PositiveInt
    block_sha256: Sha256
    slot: str
    item_index: int
    text: Text
    normalized_text: str
    owner: Text
    next_step: Text
    state: Literal["open", "stalled", "closed"]
    lane: Text
    park_reason: str
    calendar_stopgap: bool
    approval: Literal["not_needed", "waiting", "approved"]
    due_at: str | None = None
    last_moved_at: Text
    stalled_at: str | None = None
    receipt: str | None = None


class CommitmentCandidateRow(SsotModel):
    """One proposed commitment waiting for a yes or no."""

    id: Text
    date: IsoDate
    question_id: Text
    key: Text
    block_index: PositiveInt
    block_sha256: Sha256
    text: Text
    decision: Literal["pending", "yes", "no"]
    created_at: Text
    decided_at: str | None = None
