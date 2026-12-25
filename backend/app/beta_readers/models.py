from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

Patience = Literal["low", "medium", "high"]
Focus = Literal["plot", "characters", "worldbuilding", "romance", "action"]
FOCUS_VALUES: tuple[Focus, ...] = ("plot", "characters", "worldbuilding", "romance", "action")
PATIENCE_VALUES: tuple[Patience, ...] = ("low", "medium", "high")

MAX_PERSONAS = 5
DEFAULT_SUGGESTIONS = 3
MAX_PEEVES = 10

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Medium = Annotated[str, StringConstraints(strip_whitespace=True, max_length=800)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)]
Peeve = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


def _unique[T](values: list[T] | None) -> list[T] | None:
    """Drops duplicates and empty strings, keeping the order."""
    return None if values is None else [v for v in dict.fromkeys(values) if v]


class PersonaFields(BaseModel):
    """A reader from the book's target audience, as the author sees and edits it."""

    name: Name
    portrait: Long = ""
    age_group: Short = ""
    reading_habits: Medium = ""
    genre_expectations: Long = ""
    focus: list[Focus] = Field(default_factory=list, max_length=len(FOCUS_VALUES))
    pet_peeves: list[Peeve] = Field(default_factory=list, max_length=MAX_PEEVES)
    patience: Patience = "medium"

    @field_validator("focus", "pet_peeves")
    @classmethod
    def _dedupe(cls, v: list) -> list:
        return _unique(v)


class PersonaCreate(PersonaFields):
    active: bool = True


class PersonaUpdate(BaseModel):
    name: Name | None = None
    portrait: Long | None = None
    age_group: Short | None = None
    reading_habits: Medium | None = None
    genre_expectations: Long | None = None
    focus: list[Focus] | None = Field(default=None, max_length=len(FOCUS_VALUES))
    pet_peeves: list[Peeve] | None = Field(default=None, max_length=MAX_PEEVES)
    patience: Patience | None = None
    active: bool | None = None

    @field_validator("focus", "pet_peeves")
    @classmethod
    def _dedupe(cls, v: list | None) -> list | None:
        return _unique(v)


class Persona(PersonaCreate):
    id: int
    created_at: datetime
    updated_at: datetime


class SuggestRequest(BaseModel):
    count: int = Field(default=DEFAULT_SUGGESTIONS, ge=1, le=MAX_PERSONAS)
    # True: the suggestions replace all current personas; False: they are added.
    replace: bool = True


# --- Reading run (phases A and B) and overall report (phase C) ---

Scope = Literal["all", "sample", "changed"]
ModelChoice = Literal["sonnet", "opus", "haiku"]
Category = Literal["boring", "confusing", "character", "immersion_break", "emotional", "highlight"]
CATEGORIES: tuple[Category, ...] = (
    "boring",
    "confusing",
    "character",
    "immersion_break",
    "emotional",
    "highlight",
)
Severity = Literal["low", "medium", "high"]
SEVERITIES: tuple[Severity, ...] = ("low", "medium", "high")
Continue = Literal["yes", "hesitant", "no"]
Feeling = Literal["likes", "indifferent", "annoyed"]
JobStatus = Literal["in_progress", "ended", "failed"]
Phase = Literal["recaps", "reactions", "report", "done"]
TwistVerdict = Literal["predicted", "fair", "unprepared"]
CharacterVerdictKind = Literal["carries", "flat", "annoying"]

MAX_FINDINGS = 6
MAX_TOP_FINDINGS = 10


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


class RunRequest(BaseModel):
    # all: every approved chapter, read fresh; sample: the first `sample` approved chapters;
    # changed: every approved chapter, reusing reactions whose input did not change.
    scope: Scope = "all"
    sample: int = Field(default=3, ge=1, le=500)
    model: ModelChoice = "sonnet"


class ReaderFinding(BaseModel):
    quote: str
    category: Category
    severity: Severity = "medium"
    explanation: str = ""
    offset: int | None = None
    length: int | None = None


class CharacterReaction(BaseModel):
    name: str
    reaction: Feeling
    reason: str = ""


class Reaction(BaseModel):
    """What one persona experienced while reading one chapter."""

    persona_id: int
    engagement: int
    would_continue: Continue
    continue_reason: str = ""
    stop_quote: str = ""
    impression: str = ""
    findings: list[ReaderFinding] = Field(default_factory=list)
    characters: list[CharacterReaction] = Field(default_factory=list)
    guesses: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)

    @field_validator("engagement")
    @classmethod
    def _engagement(cls, v: int) -> int:
        return _clamp(v, 1, 10)

    @field_validator("findings")
    @classmethod
    def _findings(cls, v: list[ReaderFinding]) -> list[ReaderFinding]:
        return v[:MAX_FINDINGS]


class BetaError(BaseModel):
    code: str
    params: dict[str, object] = Field(default_factory=dict)


class BetaJob(BaseModel):
    id: int
    status: JobStatus
    phase: Phase
    scope: Scope
    model: str
    chapters: list[int]
    personas: list[int]
    states: dict[str, str] = Field(default_factory=dict)
    # Error code by chapter, or "report"; with its params if its text needs them
    errors: dict[str, str | BetaError] = Field(default_factory=dict)
    counts: dict[str, int] = Field(default_factory=dict)
    created_at: datetime
    finished_at: datetime | None = None


class CurvePoint(BaseModel):
    chapter: int
    engagement: int
    would_continue: Continue


class PersonaCurve(BaseModel):
    persona_id: int
    name: str
    points: list[CurvePoint]
    stop_chapter: int | None = None
    stop_quote: str = ""


class PersonaVerdict(BaseModel):
    persona_id: int
    name: str = ""
    stars: int
    would_recommend: bool
    would_buy_next: bool
    review: str = ""

    @field_validator("stars")
    @classmethod
    def _stars(cls, v: int) -> int:
        return _clamp(v, 1, 5)


class TwistCheck(BaseModel):
    reveal: str
    chapter: int
    verdict: TwistVerdict
    predicted_in: int | None = None
    explanation: str = ""


class CharacterVerdict(BaseModel):
    name: str
    verdict: CharacterVerdictKind
    consensus: bool = True
    explanation: str = ""


class Ending(BaseModel):
    payoff: str = ""
    open_questions: list[str] = Field(default_factory=list)


class TopFinding(ReaderFinding):
    chapter: int
    personas: list[int] = Field(default_factory=list)


class BetaReport(BaseModel):
    job_id: int
    model: str
    created_at: datetime
    chapters: list[int]
    curves: list[PersonaCurve]
    personas: list[PersonaVerdict]
    twists: list[TwistCheck] = Field(default_factory=list)
    characters: list[CharacterVerdict] = Field(default_factory=list)
    ending: Ending = Field(default_factory=Ending)
    top_findings: list[TopFinding] = Field(default_factory=list)


# --- Chapter panel and hand-over to the M20 auto-fix ---

IssueState = Literal["open", "fixed", "dismissed"]


class ChapterReaction(BaseModel):
    """One persona's reaction to the chapter, without its findings (listed separately)."""

    persona_id: int
    name: str
    engagement: int
    would_continue: Continue
    continue_reason: str = ""
    stop_quote: str = ""
    impression: str = ""
    # The chapter text changed since this reaction was read
    outdated: bool = False
    created_at: datetime


class ChapterFinding(ReaderFinding):
    """A finding anchored in the current chapter text (offset None: the quote is gone)."""

    persona_id: int
    name: str
    outdated: bool = False
    fingerprint: str
    # State of the chapter issue with this fingerprint (source `beta_reader`), if any
    issue_id: int | None = None
    issue_status: IssueState | None = None


class BetaChapter(BaseModel):
    chapter: int
    outdated: bool
    reactions: list[ChapterReaction]
    findings: list[ChapterFinding]


class AddIssuesRequest(BaseModel):
    # Fingerprints of the findings to add; None adds every non-positive finding of the chapter
    fingerprints: list[str] | None = None


class AddIssuesResult(BaseModel):
    issue_ids: list[int]
    # Findings not added: dismissed before, or their quote is no longer in the chapter
    skipped_dismissed: int = 0
    skipped_missing: int = 0
