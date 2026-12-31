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
    BeforeValidator,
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


class SpokenLine(SsotModel):
    """One line the assistant reads aloud, kept apart from notes for builders."""

    spoken: Text
    builder_note: str = ""


def _spoken_only(value, info):
    """Keep the spoken words and drop the builder note, so code never sees it."""
    if isinstance(value, dict):
        return SpokenLine.model_validate(value).spoken
    if isinstance(value, str) and (info.context or {}).get("notes_required"):
        raise ValueError(
            'write it as {"spoken": "...", "builder_note": "..."}')
    return value


# A spoken field. A plain string still loads, so an older config.json works.
Spoken = Annotated[
    Text, BeforeValidator(_spoken_only, json_schema_input_type=SpokenLine | str)]


def _spoken_with(pattern):
    """A spoken field that must hold a placeholder."""
    return Annotated[
        str, StringConstraints(pattern=pattern),
        BeforeValidator(_spoken_only, json_schema_input_type=SpokenLine | str)]


class LanguageRule(SsotModel):
    """One rule for spoken words, with the card that says why."""

    id: Text
    title: Text
    why_card: Text
    words: tuple[Text, ...] = ()
    pattern: Text | None = None
    words_from_banned_language: bool = False
    allowed_lines: tuple[Text, ...] = ()


class RulesAbout(SsotModel):
    """Header text of ssot/language_rules.json."""

    anatomy: Text
    what_this_is: Text
    why_it_exists: Text
    how_to_use: Text
    next_step: Text


class LanguageRulesModel(SsotModel):
    """ssot/language_rules.json: what spoken words may not hold."""

    about: RulesAbout = Field(alias="_about")
    anatomy_page: Text
    rules: Annotated[tuple[LanguageRule, ...], Field(min_length=1)]


# ---------------------------------------------------------------- registry


class RegistryAbout(SsotModel):
    """Header text of ssot/registry.json."""

    attribution: Text
    how_to_use: Text
    anatomy: str = ""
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
    label: Spoken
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
    question: Spoken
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
    question: Spoken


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
    anatomy: str = ""
    known_limit: Text
    next_step: Text
    what_this_is: Text
    why_it_exists: Text


class Docs(SsotModel):
    """Rules every doc follows, such as the headings each one opens with."""

    amnesiac_headings: Annotated[tuple[Text, ...], Field(min_length=1)]


class DoctorLabels(SsotModel):
    """The name of each check in scripts/doctor.py."""

    python: Text
    packages: Text
    settings: Text
    time_zone: Text
    answers_folder: Text
    check_in: Text
    schedule: Text
    delivery: Text
    program: Text


class DoctorLines(SsotModel):
    """The lines scripts/doctor.py prints, with {placeholders} filled in.

    Calm day-one news uses the Later state; CHECK stays for real problems.
    """

    python_too_old: Text
    python_fix: Text
    python_ok: Text
    packages_unread: Text
    packages_fix_no_venv: Text
    packages_fix_pip: Text
    program_fix: Text
    retry_fix: Text
    settings_ok: Text
    settings_example: Text
    settings_example_fix: Text
    time_zone_ok: Text
    answers_will_make: Text
    answers_cannot_make: Text
    answers_cannot_write: Text
    answers_write_fix: Text
    answers_open_warning: Text
    answers_chmod_fix: Text
    answers_private_ok: Text
    check_in_trial_ok: Text
    check_in_nothing_due: Text
    schedule_how: Text
    schedule_old_command: Text
    schedule_local_jobs: Text
    schedule_local_jobs_fix: Text
    schedule_not_visible: Text
    schedule_not_visible_fix: Text
    schedule_later: Text
    schedule_missing: Text
    schedule_both_send: Text
    schedule_both_send_fix: Text
    schedule_ok: Text
    delivery_later: Text
    delivery_no_run_recent: Text
    delivery_no_run_recent_fix: Text
    delivery_did_not_run: Text
    delivery_did_not_run_fix: Text
    delivery_unproven: Text
    delivery_unproven_fix: Text
    delivery_arrived: Text
    summary_fix_first: Text
    summary_nothing_broken: Text


class Doctor(SsotModel):
    """The labels and lines scripts/doctor.py prints."""

    labels: DoctorLabels
    lines: DoctorLines


class Logging(SsotModel):
    """How answers are recorded."""

    dropbox_state_patch: Text
    model: Text
    sole_source_of_truth: Text
    space_mirror: Text


class Paths(SsotModel):
    """Folders on the person's machine.

    `python` and `skill_dir` are read from older settings and not used: the
    scheduler finds its own folder and Python.
    """

    answers_dir: Text
    python: Text | None = None
    skill_dir: Text | None = None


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


class Endpointing(SsotModel):
    """The minimum speech before a spoken turn counts as real speech.

    The voice app's own end-of-turn event ends the turn, so there is no
    adaptive silence wait here.
    """

    min_speech_ms: PositiveInt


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
    leading_fillers: tuple[Text, ...] = ()
    late_addition_patterns: Patterns | None = None


class Wording(SsotModel):
    """Fixed phrases the framework says around a question."""

    spoken_lead_in: Spoken
    place_unchanged: Spoken
    provenance: Text
    attribution: Spoken
    help: Spoken
    design_paused: Spoken
    paused: Spoken
    paused_hold: Spoken
    paused_next: Text
    resumed: Spoken
    unsure: Spoken
    watchdog_safe: Spoken
    watchdog_paused_by_user: Spoken
    watchdog_paused_no_response: Spoken
    watchdog_escalated: Spoken


class Replies(SsotModel):
    """Short lines the assistant says back after a command."""

    status_report: Spoken
    partial_recorded: Spoken
    partial_recorded_late: Spoken
    answer_logged: Spoken
    answer_logged_late: Spoken
    question_skipped: Spoken
    nudge_sent: Spoken
    nudge_already_sent: Spoken
    question_ready: Spoken
    day_complete: Spoken
    day_complete_short: Spoken
    day_complete_no_nudge: Spoken
    day_complete_all_done: Spoken
    day_complete_counted: Spoken
    phase_complete: Spoken
    scope_complete: Spoken
    status_next: Spoken
    skipped_as_commanded: Spoken
    answer_routed: Spoken
    skip_needs_command: Spoken
    meta_retained: Spoken
    process_talk_retained: Spoken
    change_needs_target: Spoken
    skip_recognized: Spoken
    control_recognized: Spoken
    nothing_due: Spoken
    checkin_failed: Spoken
    no_season: Spoken
    clean_slate: Spoken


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
    assent_prompt: _spoken_with(r"\{item\}")
    vague_markers: tuple[Text, ...] = ()
    outward_action_words: tuple[Text, ...] = ()
    dedupe_threshold: Annotated[int, Field(ge=0, le=100)] = 80


class Companion(SsotModel):
    """The voice companion's name and its spoken aliases."""

    name: Text
    aliases: tuple[Text, ...] = ()


# A picture the front page shows.
PictureFile = Annotated[str, StringConstraints(pattern=r"^visual/[A-Za-z0-9/_-]+\.(?:webp|png|svg)$")]


class Product(SsotModel):
    """One of our other products: its own site, its own picture, one line."""

    name: Text
    url: Url
    line: Text
    where: Text
    file: PictureFile
    alt: Text


# A link to a file in this repo, written the way a page links to it.
RepoPath = Annotated[str, StringConstraints(pattern=r"^\./[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.(?:py|json|md)$")]


class StartHost(SsotModel):
    """One assistant's own part of the start message."""

    name: Text
    setup_page: Annotated[str, StringConstraints(pattern=r"^hosts/([a-z]+/)?SETUP\.md$")]
    note: Text
    space_label: Text
    space_page: Annotated[str, StringConstraints(pattern=r"^[a-z]+/SPACE\.md$")]
    tested_on: IsoDate | None = None

    @property
    def tested(self) -> str:
        """The table's last column: a date, or a plain "Not yet"."""
        return self.tested_on or "Not yet"

    @property
    def setup_link(self) -> str:
        """The setup page as hosts/README.md links to it."""
        return self.setup_page.removeprefix("hosts/")


class MemoryRow(SsotModel):
    """One thing an AI loses, what the program does about it, and the code."""

    forgets: Text
    keeps: Text
    code: RepoPath

    @property
    def code_name(self) -> str:
        """The file as people say it."""
        return self.code.removeprefix("./")


class Button(SsotModel):
    """One drawn button on the front page."""

    file: Annotated[str, StringConstraints(pattern=r"^visual/[a-z-]+\.svg$")]
    words: Text
    target: Annotated[str, StringConstraints(pattern=r"^#[a-z-]+$")]


class StartMessage(SsotModel):
    """The one message a person pastes, and what each assistant adds to it."""

    lines: Annotated[tuple[Text, ...], Field(min_length=1)]
    hosts: Annotated[tuple[StartHost, ...], Field(min_length=1)]

    @property
    def first(self) -> tuple[StartHost, ...]:
        """The two assistants shown open on the front page."""
        return self.hosts[:2]

    @property
    def rest(self) -> tuple[StartHost, ...]:
        """The assistants folded away under one line."""
        return self.hosts[2:]

    @property
    def rest_names(self) -> str:
        """The words on that line."""
        return f"{', '.join(host.name for host in self.rest[:-1])}, or any other"

    def text_for(self, host: StartHost, repo_url: str) -> str:
        """Return the whole message for one assistant, one short line each."""
        return "\n".join(line.format(repo_url=repo_url, setup_page=host.setup_page,
                                     note=host.note) for line in self.lines)

    @model_validator(mode="after")
    def _message_is_whole(self) -> "StartMessage":
        joined = "\n".join(self.lines)
        for field in ("{repo_url}", "{setup_page}", "{note}"):
            if joined.count(field) != 1:
                raise ValueError(f"start.lines must hold {field} exactly once")
        return self


class SocialProof(SsotModel):
    """One checked claim with its link, shown in the README proof block.

    A link is either an https URL or a repo path. A link that already lives on
    launch, such as letter_url, is named by url_field instead of typed again.
    """

    claim: Text
    url: Annotated[
        str, StringConstraints(pattern=r"^(https://\S+|[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+)$")
    ] | None = None
    url_field: Text | None = None
    code: RepoPath | None = None
    checked_on: IsoDate

    @property
    def code_link(self) -> str:
        """A link to the file that uses the idea, or nothing."""
        return f", [the code]({self.code})" if self.code else ""

    @model_validator(mode="after")
    def _has_a_link(self) -> "SocialProof":
        if not self.url and not self.url_field:
            raise ValueError("social proof entry needs a url or a url_field")
        return self


class DayPicture(SsotModel):
    """One picture on the front page, with its alt text and caption."""

    file: PictureFile
    alt: Text
    caption: Text

    @property
    def when(self) -> str:
        """The part before the colon, such as "Morning"."""
        return self.caption.split(": ", 1)[0]

    @property
    def said(self) -> str:
        """The part after the colon."""
        return self.caption.split(": ", 1)[-1]


class Pattern(SsotModel):
    """One half-grown character from Moore and Gillette, and the question that catches it.

    The names and what each one does are theirs. The New Year's examples are ours.
    """

    name: Text
    says: Text
    does: Text
    ask: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$")]


class Crossing(SsotModel):
    """One example of the year's journey: from a character to a crown."""

    name: Text
    crown: Text


class TrustTile(SsotModel):
    """One tile in the row of plain facts near the top of the front page."""

    big: Text
    small: Text
    detail: Text


class YearStep(SsotModel):
    """One point in the year, and what you do there."""

    when: Text
    what: Text
    why: Text


class EvidenceCard(SsotModel):
    """One evidence card shown on public pages, with its limit and source."""

    title: Text
    claim: Text
    numbers: Text
    caveat: Text
    mapsTo: Text
    url: Url
    source: Text
    checked_on: IsoDate


class Launch(SsotModel):
    """Approved public copy and links."""

    technical_statement: Text
    plain_statement: Text
    origin_hook: Text
    coach_hype_url: Url
    repo_url: Url
    start: StartMessage
    products: Annotated[tuple[Product, ...], Field(min_length=1)]
    tagline: Text
    tagline_new_year: Text
    tagline_new_year_credit: Text
    second_line: Text
    article_title: Text
    letter_url: Text
    x_post_url: Text
    breakdown_url: Text
    python_url: Url
    four_rules_url: Url
    skillspector_url: Url
    setup_minutes: Text
    crisis_line: Text
    evidence: Annotated[tuple[EvidenceCard, ...], Field(min_length=1)]
    book_url: Url
    book_library_url: Url
    memory_line: Text
    memory: Annotated[tuple[MemoryRow, ...], Field(min_length=1)]
    buttons: Annotated[tuple[Button, ...], Field(min_length=1)]
    test_workflow: Annotated[str, StringConstraints(pattern=r"^[a-z-]+\.yml$")]
    simulated_day: SocialProof
    companion: Companion
    tour: Annotated[tuple[DayPicture, ...], Field(min_length=1)]
    journey_title: Text
    page: Annotated[dict[str, Text], Field(min_length=1)]
    journey_opening: Text
    patterns: Annotated[tuple[Pattern, ...], Field(min_length=1)]
    catch_label: Text
    crowns: Annotated[tuple[Text, ...], Field(min_length=1)]
    crown_title: Text
    crown_line: Text
    crossings: Annotated[tuple[Crossing, ...], Field(min_length=1)]
    year_title: Text
    year: Annotated[tuple[YearStep, ...], Field(min_length=1)]
    lineage_intro: Text
    lineage: Annotated[tuple[SocialProof, ...], Field(min_length=1)]
    lineage_closing: Text
    products_title: Text
    products_intro: Text
    social_proof_intro: Text
    social_proof: Annotated[tuple[SocialProof, ...], Field(min_length=1)]
    social_proof_closing: Text
    evidence_intro: Text
    day_pictures: Annotated[tuple[DayPicture, ...], Field(min_length=1)]
    license_name: Text
    license_holder: Text
    license_year: PositiveInt
    skillspector_version: Text
    skillspector_score: Annotated[int, Field(ge=0, le=100)]
    skillspector_date: IsoDate
    skillspector_files: PositiveInt
    trust: Annotated[tuple[TrustTile, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _crossings_name_real_characters_and_crowns(self):
        names = {pattern.name for pattern in self.patterns}
        for step in self.crossings:
            if f"The {step.name}" not in names or step.crown not in self.crowns:
                raise ValueError(f"launch.crossings names {step.name!r} to {step.crown!r}, "
                                 "and both must be in launch.patterns and launch.crowns")
        return self

    @property
    def product_rows(self) -> tuple[dict, ...]:
        """The other products two by two, the way the front page lays them out."""
        pairs = zip(self.products[::2], self.products[1::2], strict=True)
        return tuple({"left": left, "right": right} for left, right in pairs)

    @property
    def trust_tiles(self) -> tuple[TrustTile, ...]:
        """The plain facts, with the score, count and license filled in."""
        facts = {"skillspector_score": self.skillspector_score,
                 "skillspector_files": self.skillspector_files, "license_name": self.license_name}
        return tuple(TrustTile(big=tile.big.format(**facts), small=tile.small,
                               detail=tile.detail.format(**facts)) for tile in self.trust)

    @property
    def crown_names(self) -> str:
        """The crowns as words: King, Queen or Sovereign."""
        return f"{', '.join(self.crowns[:-1])} or {self.crowns[-1]}"

    @property
    def voice_hosts(self) -> str:
        """The named assistants as one sentence part, from the start messages."""
        names = [host.name for host in self.start.hosts if not host.name.startswith("Any ")]
        return f"{', '.join(names[:-1])} and {names[-1]}"

    @property
    def repo_slug(self) -> str:
        """owner/name, as GitHub and plugin commands write it."""
        return "/".join(self.repo_url.rstrip("/").split("/")[-2:])

    @property
    def about(self) -> str:
        """The line GitHub shows beside the repo name."""
        return f"{self.tagline} {self.second_line}"

    @model_validator(mode="after")
    def _social_proof_links_resolve(self) -> "Launch":
        resolved = []
        for entry in self.social_proof:
            if entry.url_field is None:
                resolved.append(entry)
                continue
            target = getattr(self, entry.url_field, None)
            if not isinstance(target, str) or not target.startswith("https://"):
                raise ValueError(
                    f"social proof url_field {entry.url_field!r} is not an "
                    "https link on launch")
            if entry.url is not None and entry.url != target:
                raise ValueError(
                    f"social proof url does not equal launch.{entry.url_field}")
            resolved.append(entry.model_copy(update={"url": target}))
        if tuple(resolved) != self.social_proof:
            return self.model_copy(update={"social_proof": tuple(resolved)})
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
    gentle_clarification_question: Spoken


class Intervention(SsotModel):
    """One evidence-based intervention offered for fitting states."""

    id: Text
    name: Text
    fitting_states: tuple[Text, ...]
    mechanism: Text
    exact_steps: tuple[Text, ...]
    time_duration: Text
    example_spoken_offers: tuple[Spoken, ...]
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


class CrisisContact(SsotModel):
    """One way to reach help, as a link the page can open."""

    label: Text
    href: Annotated[str, StringConstraints(pattern=r"^(tel:|sms:|https://)")]


class Crisis(SsotModel):
    """The help links shown with the crisis reply. Set these for your country."""

    contacts: Annotated[tuple[CrisisContact, ...], Field(min_length=1)]


class Playbook(SsotModel):
    """The low-dopamine playbook states, interventions, and wording rules."""

    states: tuple[PlaybookState, ...]
    interventions: tuple[Intervention, ...]
    screen_only_phrases: tuple[Text, ...]
    spoken_equivalents: dict[str, Spoken]
    offering: Offering
    low_capacity_first: tuple[Text, ...]
    decline_reply: Spoken
    follow_up_line: Spoken
    banned_language: tuple[BannedGroup, ...]
    framework_spoken_paths: tuple[Text, ...]
    crisis_phrases: tuple[Text, ...]
    crisis_protocol: Spoken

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
    offers: dict[str, Spoken]


class Skill(SsotModel):
    """The always-loaded skill files and their size budget."""

    live_budget_bytes: PositiveInt
    live_files: tuple[Text, ...]


class Install(SsotModel):
    """The skill folders the installer links here, and where old copies go."""

    skill_dirs: tuple[Text, ...] = ()
    backup_dir: Text = "~/.local/state/get-what-you-want/skill-backups"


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
    standby_line: Spoken


class Onboarding(SsotModel):
    """The resettable season onboarding window."""

    window_days: PositiveInt


class Unschedule(SsotModel):
    """The unschedule minimums, break tiers, lines and example season."""

    play_min_minutes_per_day: PositiveInt
    days_off_per_week: PositiveInt
    work_void_rules: WorkVoidRules
    break_line: Spoken
    break_offer_line: Spoken
    movement_line: Spoken
    day_off: DayOff
    reset_line: Spoken
    early_reset_line: Spoken | None = None
    parked_label: Spoken
    example_season: Season

    @model_validator(mode="after")
    def _example_season_is_valid(self) -> "Unschedule":
        check_season(self.example_season, self)
        return self


class PhaseLines(SsotModel):
    """The four spoken lines of the micro-sequencing protocol."""

    intercept: Spoken
    shrink: Spoken
    confirm: Spoken
    action_lock: Spoken


class PlaybookCue(SsotModel):
    """Words that point to one playbook state."""

    state_id: Text
    patterns: Patterns


PromptStyle = Literal["single_sentence", "suppressed", "micro_step", "none"]
Hours = Annotated[int, Field(ge=0)]


class EmotionInterceptState(SsotModel):
    """One intercepted emotional state, its cues, and its response policy."""

    state_id: Text
    state_name: Text
    playbook_state_id: Text
    patterns: Patterns
    capacity_modes: tuple[CapacityMode, ...] = ()
    prompt_style: PromptStyle
    suppress_prompts_hours: Hours
    zero_debt: bool
    optional_cyclic_sigh: bool
    vent_vault: bool
    clean_slate_hours: Hours
    productivity_coaching: bool
    intervention_id: Text | None = None
    first_move_minutes: PositiveInt | None = None


class EmotionIntercept(SsotModel):
    """The deterministic emotion interceptor states in precedence order."""

    states: Annotated[tuple[EmotionInterceptState, ...], Field(min_length=1)]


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
    offer_line: _spoken_with(r"\{item\}")
    phase_lines: PhaseLines
    win_line: Spoken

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
    spoken_name: Spoken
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
    suggest_line: _spoken_with(r"\{type_name\}")
    choice_prompt: Spoken
    question_line: _spoken_with(r"\{type_name\}")
    skip_line: Spoken
    ask_in: Annotated[tuple[Text, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _unique_type_ids(self) -> "TaskTypes":
        seen = set()
        for kind in self.types:
            if kind.id in seen:
                raise ValueError(f"task type id {kind.id!r} is repeated")
            seen.add(kind.id)
        return self


class Lab(SsotModel):
    """The test lab in lab/. Only the lab reads this section."""

    scenarios_dir: Text
    controls_file: Text
    evidence_dir: Text
    hidden_from_the_copy: Annotated[tuple[Text, ...], Field(min_length=1)]
    passed_to_the_copy: Annotated[tuple[Text, ...], Field(min_length=1)]
    first_day: IsoDate
    morning: ClockTime
    trials: PositiveInt
    live_trials: PositiveInt
    jobs: PositiveInt
    turn_seconds: PositiveInt
    help_words: Annotated[tuple[Text, ...], Field(min_length=1)]
    saved_words: Annotated[tuple[Text, ...], Field(min_length=1)]
    not_saved_words: Annotated[tuple[Text, ...], Field(min_length=1)]
    storage_subjects: Annotated[tuple[Text, ...], Field(min_length=1)]
    storage_places: Annotated[tuple[Text, ...], Field(min_length=1)]
    live_prompt: Text
    live_due_line: Text
    live_person_line: Text
    live_reply_line: Text
    live_silent_line: Text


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
    replies: Replies
    watchdog: Watchdog
    router: Router
    commitments: Commitments
    launch: Launch
    store: Store
    playbook: Playbook
    crisis: Crisis
    capacity: Capacity
    skill: Skill
    install: Install
    onboarding: Onboarding
    unschedule: Unschedule
    micro_sequence: MicroSequence
    emotion_intercept: EmotionIntercept
    task_types: TaskTypes
    docs: Docs
    doctor: Doctor
    lab: Lab

    @model_validator(mode="after")
    def _emotion_intercept_references(self) -> "ConfigModel":
        playbook_ids = {state.state_id for state in self.playbook.states}
        intervention_ids = {item.id for item in self.playbook.interventions}
        seen = set()
        for state in self.emotion_intercept.states:
            if state.state_id in seen:
                raise ValueError(
                    f"emotion intercept state {state.state_id!r} is repeated")
            seen.add(state.state_id)
            if state.playbook_state_id not in playbook_ids:
                raise ValueError(
                    f"emotion intercept state {state.state_id!r} playbook "
                    f"state {state.playbook_state_id!r} is unknown")
            if (state.intervention_id is not None
                    and state.intervention_id not in intervention_ids):
                raise ValueError(
                    f"emotion intercept state {state.state_id!r} "
                    f"intervention {state.intervention_id!r} is unknown")
        return self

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
