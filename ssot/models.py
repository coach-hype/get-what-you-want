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
import re
from typing import Annotated, Literal, get_args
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
IsoDate = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]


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


class OnboardingQuestion(SsotModel):
    """One season onboarding question, apart from the daily phases."""

    id: Text
    key: Text
    question: Text


class RegistryModel(SsotModel):
    """ssot/registry.json: question wording, ids, keys, slots, and order."""

    about: RegistryAbout = Field(alias="_about")
    registry_version: Text
    approved_totals: ApprovedTotals
    phases: Annotated[tuple[Phase, ...], Field(min_length=1)]
    onboarding: Annotated[tuple[OnboardingQuestion, ...], Field(min_length=1)]
    version: Text

    @model_validator(mode="after")
    def _unique_ids_and_keys(self) -> "RegistryModel":
        questions = [q for phase in self.phases for q in phase.questions]
        questions.extend(self.onboarding)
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


class Docs(SsotModel):
    """Rules every doc follows, such as the headings each one opens with."""

    amnesiac_headings: Annotated[tuple[Text, ...], Field(min_length=1)]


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
    min_speech_ms: PositiveInt
    turn_type_by_phase: TurnTypeByPhase

    @model_validator(mode="after")
    def _base_inside_bounds(self) -> "Endpointing":
        if not self.min_ms <= self.base_ms <= self.max_ms:
            raise ValueError("needs min_ms <= base_ms <= max_ms")
        return self


class Watchdog(SsotModel):
    """How long each watchdog waits, in seconds, and how often it retries."""

    delivery_wait: PositiveNumber
    delivery_retries: Annotated[int, Field(ge=0)]
    response_wait: PositiveNumber
    response_retries: Annotated[int, Field(ge=0)]
    max_outage_wait: PositiveNumber


def _compiles(pattern: str) -> str:
    """Refuse a pattern that is not a regular expression."""
    try:
        re.compile(pattern)
    except re.error as exc:
        raise ValueError(f"{pattern!r} is not a regular expression: {exc}") from exc
    return pattern


Pattern = Annotated[Text, AfterValidator(_compiles)]
Patterns = Annotated[tuple[Pattern, ...], Field(min_length=1)]


class Router(SsotModel):
    """Limits and whole-sentence patterns that tell an answer from process talk.

    The pattern lists may be missing, so a settings file from before 3.1.0 loads.
    """

    low_confidence: Annotated[float, Field(ge=0, le=1)]
    pause_patterns: Patterns | None = None
    skip_patterns: Patterns | None = None
    explain_patterns: Patterns | None = None
    repeat_patterns: Patterns | None = None
    change_patterns: Patterns | None = None


class Wording(SsotModel):
    """Fixed phrases the framework says around a question."""

    spoken_lead_in: Text
    place_unchanged: Text
    provenance: Text
    attribution: Text
    help: Text
    design_paused: Text
    paused: Text
    resumed: Text
    unsure: Text
    watchdog_safe: Text
    watchdog_paused_by_user: Text
    watchdog_paused_no_response: Text
    watchdog_escalated: Text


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


class Companion(SsotModel):
    """The voice companion's name and its spoken aliases."""

    name: Text
    aliases: tuple[Text, ...] = ()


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
    tagline: Text
    tagline_new_year: Text
    tagline_new_year_credit: Text
    second_line: Text
    article_title: Text
    letter_url: Text
    x_post_url: Text
    breakdown_url: Text
    hosts: Text
    companion: Companion
    on_ramp: Text
    walkthroughs: Annotated[tuple[Walkthrough, ...], Field(min_length=1)]
    license_holder: Text
    license_year: PositiveInt
    skillspector_version: Text
    skillspector_score: Annotated[int, Field(ge=0, le=100)]
    skillspector_date: IsoDate

    @model_validator(mode="after")
    def _walkthroughs_match_products(self) -> "Launch":
        product_names = [product.name for product in self.products]
        walkthrough_names = [item.product for item in self.walkthroughs]
        if walkthrough_names != product_names:
            raise ValueError(
                "walkthrough products must equal product names in order: "
                f"{walkthrough_names!r} != {product_names!r}")
        return self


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


CapacityMode = Literal["FULL", "LIGHT", "MINIMUM", "REST"]


class PlaybookState(SsotModel):
    """One neurocognitive friction state and how to notice it."""

    state_id: Text
    state_name: Text
    neurobiological_mechanism: Text
    typical_phrases: tuple[Text, ...]
    voice_and_behavioral_cues: tuple[Text, ...]
    confidence_threshold: Annotated[float, Field(ge=0, le=1)]
    gentle_clarification_question: Text


class Intervention(SsotModel):
    """One evidence-based intervention offered for fitting states."""

    id: Text
    name: Text
    fitting_states: tuple[Text, ...]
    mechanism: Text
    exact_steps: tuple[Text, ...]
    time_duration: Text
    example_spoken_offers: tuple[Text, ...]
    contraindications: Text
    evidence_strength: Text
    source: Literal["playbook", "authored"]


class Offering(SsotModel):
    """How many choices to offer, and the Rule of Three on overwhelm."""

    default_count: PositiveInt
    overwhelm_state: Text
    overwhelm_count: PositiveInt
    rule_of_three: tuple[Text, ...]


class BannedGroup(SsotModel):
    """One group of banned phrases and the replacements to say instead."""

    phrases: tuple[Text, ...]
    replacements: tuple[Text, ...]


class Playbook(SsotModel):
    """The low-dopamine playbook states, interventions, and wording rules."""

    states: tuple[PlaybookState, ...]
    interventions: tuple[Intervention, ...]
    screen_only_phrases: tuple[Text, ...]
    spoken_equivalents: dict[str, Text]
    offering: Offering
    low_capacity_first: tuple[Text, ...]
    decline_reply: Text
    follow_up_line: Text
    banned_language: tuple[BannedGroup, ...]
    framework_spoken_paths: tuple[Text, ...]
    crisis_phrases: tuple[Text, ...]
    crisis_protocol: Text

    @model_validator(mode="after")
    def _unique_ids_and_references(self) -> "Playbook":
        state_ids = set()
        for state in self.states:
            if state.state_id in state_ids:
                raise ValueError(f"state id {state.state_id!r} is repeated")
            state_ids.add(state.state_id)
        intervention_ids = set()
        for intervention in self.interventions:
            if intervention.id in intervention_ids:
                raise ValueError(f"intervention id {intervention.id!r} is repeated")
            intervention_ids.add(intervention.id)
            for state_id in intervention.fitting_states:
                if state_id not in state_ids:
                    raise ValueError(
                        f"intervention {intervention.id!r} has unknown fitting "
                        f"state {state_id!r}")
        if self.offering.overwhelm_state not in state_ids:
            raise ValueError(
                f"offering overwhelm_state {self.offering.overwhelm_state!r} "
                "is unknown")
        for intervention_id in self.spoken_equivalents:
            if intervention_id not in intervention_ids:
                raise ValueError(
                    f"spoken_equivalents key {intervention_id!r} is unknown")
        for intervention_id in self.low_capacity_first:
            if intervention_id not in intervention_ids:
                raise ValueError(
                    f"low_capacity_first id {intervention_id!r} is unknown")
        return self


class StepDown(SsotModel):
    """One allowed capacity mode step-down for a state."""

    state: Text
    from_mode: CapacityMode
    to_mode: CapacityMode


class Capacity(SsotModel):
    """Capacity modes, their offers, and the step-down map."""

    default_mode: CapacityMode
    confidence_cutoff: Annotated[float, Field(ge=0, le=1)]
    owner_only_mode: CapacityMode
    owner_reason: Text
    step_down: tuple[StepDown, ...]
    offers: dict[str, Text]


class Skill(SsotModel):
    """The always-loaded skill files and their size budget."""

    live_budget_bytes: PositiveInt
    live_files: tuple[Text, ...]


class Install(SsotModel):
    """The folders the skill installer copies the skill into."""

    skill_dirs: tuple[Text, ...] = ()


Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAYS = get_args(Weekday)


class Block(SsotModel):
    """A fixed calendar block during the season."""

    id: Text
    label: Text
    days: Annotated[tuple[Weekday, ...], Field(min_length=1)]
    start: ClockTime
    end: ClockTime


class PlayBlock(SsotModel):
    """A defended guilt-free play block, scheduled before any work."""

    id: Text
    label: Text
    days: Annotated[tuple[Weekday, ...], Field(min_length=1)]
    start: ClockTime
    end: ClockTime
    min_minutes: PositiveInt
    defended: Literal[True]
    category: Text


class Season(SsotModel):
    """One validated season: rest and play first, never booked work."""

    season_label: Text
    self_care: tuple[Block, ...]
    hard_landscape: tuple[Block, ...]
    guilt_free_play: tuple[PlayBlock, ...]
    day_off: Weekday


def _field(value, name, default=None):
    """Read a model or plain dict field."""
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _minutes(clock):
    """Turn an HH:MM clock time into minutes after midnight."""
    hours, minutes = clock.split(":")
    return int(hours) * 60 + int(minutes)


def check_season(season, rules):
    """Refuse a season with under-minimum play, booked work, or overlaps."""
    minimum = _field(rules, "play_min_minutes_per_day")
    for block in _field(season, "hard_landscape"):
        for marker in ("id", "label", "category"):
            value = _field(block, marker)
            if isinstance(value, str) and value.lower().startswith("work_sprint"):
                raise ValueError(
                    f"Hard landscape block {_field(block, 'id')!r} books work "
                    "ahead.")
    play_by_day = {day: 0 for day in WEEKDAYS}
    for block in _field(season, "guilt_free_play"):
        for day in _field(block, "days"):
            play_by_day[day] += _field(block, "min_minutes")
    for day in WEEKDAYS:
        if play_by_day[day] < minimum:
            raise ValueError(
                f"Play on {day} is {play_by_day[day]} minutes, below the "
                f"{minimum} minute daily minimum.")
    week = 7 * 24 * 60
    intervals = []
    for field_name in ("self_care", "hard_landscape", "guilt_free_play"):
        for block in _field(season, field_name):
            start = _minutes(_field(block, "start"))
            end = _minutes(_field(block, "end"))
            if end <= start:
                end += 24 * 60
            for day in _field(block, "days"):
                offset = WEEKDAYS.index(day) * 24 * 60
                for shift in (-week, 0, week):
                    intervals.append(
                        (offset + start + shift, offset + end + shift,
                         _field(block, "id")))
    intervals.sort()
    for first, second in zip(intervals, intervals[1:]):
        if first[1] > second[0]:
            raise ValueError(
                f"Blocks {first[2]!r} and {second[2]!r} overlap.")
    return season


class BreakTier(SsotModel):
    """One break tier for a completed work sprint."""

    from_minutes: PositiveInt
    break_min: PositiveInt
    break_max: PositiveInt
    movement: bool

    @model_validator(mode="after")
    def _break_min_not_above_max(self) -> "BreakTier":
        if self.break_min > self.break_max:
            raise ValueError("break_min is above break_max")
        return self


class WorkVoidRules(SsotModel):
    """Rules for open work time and breaks after a sprint."""

    pre_booking_allowed: Literal[False]
    min_sprint_minutes: PositiveInt
    honest_start_fallback_minutes: PositiveInt
    transition_buffer_pct: PositiveNumber
    break_tiers: Annotated[tuple[BreakTier, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _break_tiers_go_up(self) -> "WorkVoidRules":
        minutes = [tier.from_minutes for tier in self.break_tiers]
        if minutes != sorted(set(minutes)):
            raise ValueError("break_tiers from_minutes go up in order")
        return self


class DayOff(SsotModel):
    """The weekly day off status line."""

    standby_line_time: ClockTime
    standby_line: Text


class Onboarding(SsotModel):
    """The resettable season onboarding window."""

    window_days: PositiveInt


class Unschedule(SsotModel):
    """The unschedule minimums, break tiers, lines and example season."""

    play_min_minutes_per_day: PositiveInt
    days_off_per_week: PositiveInt
    work_void_rules: WorkVoidRules
    break_line: Text
    break_offer_line: Text
    movement_line: Text
    day_off: DayOff
    reset_line: Text
    early_reset_line: Text | None = None
    parked_label: Text
    example_season: Season

    @model_validator(mode="after")
    def _example_season_is_valid(self) -> "Unschedule":
        check_season(self.example_season, self)
        return self


class PhaseLines(SsotModel):
    """The four spoken lines of the micro-sequencing protocol."""

    intercept: Text
    shrink: Text
    confirm: Text
    action_lock: Text


class PlaybookCue(SsotModel):
    """Words that point to one playbook state."""

    state_id: Text
    patterns: Patterns


class MicroSequence(SsotModel):
    """Triggers, step limits, and spoken lines for one tiny step at a time."""

    trigger_patterns: Annotated[tuple[Text, ...], Field(min_length=1)]
    playbook_cues: tuple[PlaybookCue, ...] = ()
    latency_trigger_ms: PositiveInt
    stall_ratio_trigger: PositiveNumber
    low_capacity_modes: Annotated[tuple[CapacityMode, ...], Field(min_length=1)]
    high_demand_quadrants: Annotated[tuple[Text, ...], Field(min_length=1)]
    no_quadrant: Text
    min_steps: PositiveInt
    max_steps: PositiveInt
    min_step_minutes: PositiveInt
    max_step_minutes: PositiveInt
    intervention_id: Text
    offer_line: Annotated[str, StringConstraints(pattern=r"\{item\}")]
    phase_lines: PhaseLines
    win_line: Text

    @model_validator(mode="after")
    def _patterns_compile(self) -> "MicroSequence":
        for pattern in self.trigger_patterns:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(
                    f"trigger pattern {pattern!r} is not a regular expression: "
                    f"{exc}") from exc
        return self

    @model_validator(mode="after")
    def _minimums_do_not_pass_maximums(self) -> "MicroSequence":
        if self.min_steps > self.max_steps:
            raise ValueError("min_steps is above max_steps")
        if self.min_step_minutes > self.max_step_minutes:
            raise ValueError("min_step_minutes is above max_step_minutes")
        return self


class TaskType(SsotModel):
    """One kind of task that can feel heavy, its keywords, and its help."""

    id: Text
    label: Text
    spoken_name: Text
    keywords: Annotated[tuple[Text, ...], Field(min_length=1)]
    intervention_id: Text


class TaskTypes(SsotModel):
    """Task type suggestion, drop patterns, question cadence, and wording."""

    types: Annotated[tuple[TaskType, ...], Field(min_length=1)]
    confidence_cutoff: Annotated[float, Field(ge=0, le=1)]
    one_match_confidence: Annotated[float, Field(ge=0, le=1)]
    tie_confidence: Annotated[float, Field(ge=0, le=1)]
    drop_threshold: PositiveInt
    drop_window_days: PositiveInt
    question_cadence_days: PositiveInt
    suggest_line: Annotated[str, StringConstraints(pattern=r"\{type_name\}")]
    choice_prompt: Text
    question_line: Annotated[str, StringConstraints(pattern=r"\{type_name\}")]
    skip_line: Text
    ask_in: Annotated[tuple[Text, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _unique_type_ids(self) -> "TaskTypes":
        seen = set()
        for kind in self.types:
            if kind.id in seen:
                raise ValueError(f"task type id {kind.id!r} is repeated")
            seen.add(kind.id)
        return self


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
    watchdog: Watchdog
    router: Router
    commitments: Commitments
    launch: Launch
    store: Store
    playbook: Playbook
    capacity: Capacity
    skill: Skill
    install: Install
    onboarding: Onboarding
    unschedule: Unschedule
    micro_sequence: MicroSequence
    task_types: TaskTypes
    docs: Docs

    @model_validator(mode="after")
    def _micro_sequence_intervention_exists(self) -> "ConfigModel":
        ids = {item.id for item in self.playbook.interventions}
        if self.micro_sequence.intervention_id not in ids:
            raise ValueError(
                "micro_sequence intervention_id "
                f"{self.micro_sequence.intervention_id!r} is not a playbook "
                "intervention")
        return self

    @model_validator(mode="after")
    def _task_types_reference_playbook_and_phases(self) -> "ConfigModel":
        ids = {item.id for item in self.playbook.interventions}
        for kind in self.task_types.types:
            if kind.intervention_id not in ids:
                raise ValueError(
                    f"task type {kind.id!r} intervention_id "
                    f"{kind.intervention_id!r} is not a playbook intervention")
        phases = type(self.endpointing.turn_type_by_phase).model_fields
        for word in self.task_types.ask_in:
            if not any(name.startswith(word) for name in phases):
                raise ValueError(
                    f"task_types ask_in word {word!r} starts no phase name")
        return self

    @model_validator(mode="after")
    def _capacity_steps_match_playbook(self) -> "ConfigModel":
        state_ids = {state.state_id for state in self.playbook.states}
        for step in self.capacity.step_down:
            if step.state not in state_ids:
                raise ValueError(
                    f"capacity step state {step.state!r} is not a playbook state")
            key = f"{step.state}.{step.to_mode}"
            if key not in self.capacity.offers:
                raise ValueError(f"capacity offers is missing {key!r}")
        return self


# -------------------------------------------------------------- store rows
# Shapes of rows in the local database. flow/store.py validates every row it
# writes and reads with these. They hold no shared values.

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


class CapacityStateRow(SsotModel):
    """The one saved capacity mode and why it was set."""

    mode: CapacityMode
    updated_at: Text
    trigger_reason: Text


class InterventionTelemetryEvent(SsotModel):
    """One help event offered or run, with no undecided fields."""

    event_id: Text
    timestamp: Text
    checkin_slot: Annotated[int, Field(ge=1, le=6)]
    detected_state: Text
    confidence_score: Annotated[float, Field(ge=0, le=1)] | None = None
    intervention_id: Text
    user_response: Literal["ACCEPTED", "DECLINED", "MODIFIED", "IGNORED"]
    execution_outcome: Literal[
        "HONEST_START_WIN", "FULL_COMPLETION", "PAUSED_CLEAN", "ABANDONED"
    ]
    capacity_mode_at_event: CapacityMode | None = None
