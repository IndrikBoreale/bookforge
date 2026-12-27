"""Models of the autopilot (M19): settings, quality gates, findings and the run log."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.costs.tracker import Budget

GateKey = Literal[
    "language", "typography", "sentence_length", "craft", "continuity", "outline", "style"
]
RunStatus = Literal["running", "finished", "cancelled", "failed", "interrupted"]
StopReason = Literal[
    "passed",
    "max_iterations",
    "run_budget",
    "project_budget",
    "no_progress",
    "cancelled",
    "text_changed",
    "failed",
    "interrupted",
]
# craft: editorial categories of M17; continuity: timeline/character state (M12);
# outline: chapter goal, threads and setups (M11)
FindingSource = Literal["craft", "continuity", "outline"]
Severity = Literal["low", "medium", "high"]
Step = Literal["draft", "check", "review", "rewrite", "verify", "final_review", "done"]


class AutopilotSettings(BaseModel):
    """Quality thresholds and limits per project (autopilot/settings.json)."""

    # Gates: a gate with enabled=False is not checked
    language_enabled: bool = True
    language_max_per_1000: float = Field(2.0, ge=0)
    typography_enabled: bool = True
    typography_max: int = Field(0, ge=0)
    sentence_length_enabled: bool = True
    sentence_length_max: int = Field(3, ge=0)
    craft_enabled: bool = True
    craft_max_high: int = Field(0, ge=0)
    craft_max_medium: int = Field(2, ge=0)
    continuity_enabled: bool = True
    continuity_max: int = Field(0, ge=0)
    outline_enabled: bool = True
    outline_max: int = Field(0, ge=0)
    style_enabled: bool = True
    style_min_score: float = Field(50.0, ge=0, le=100)
    style_max_low_share: float = Field(0.1, ge=0, le=1)
    # Limits
    max_iterations: int = Field(3, ge=1, le=10)
    max_passages: int = Field(4, ge=1, le=12)
    max_cost_usd: float = Field(2.0, gt=0)
    # Models: empty = default from the configuration
    review_model: str = ""
    verify_model: str = ""
    final_review: bool = True
    # Paragraphs that only fail the style score are revised by the local style model (M8)
    local_style_rewrite: bool = False

    @field_validator("verify_model")
    @classmethod
    def _old_default(cls, value: str) -> str:
        """Until M32 the app filled this in and saved it with every other setting, so it says
        nothing about what the author wants: the call profile decides, by default the same."""
        return "" if value.strip() == "claude-haiku-5-5" else value


class GateResult(BaseModel):
    key: GateKey
    value: float
    limit: float
    passed: bool
    # Skipped: LanguageTool or the style model not reachable, nothing to check
    skipped: bool = False


class AutopilotFinding(BaseModel):
    source: FindingSource
    category: str
    severity: Severity
    quote: str
    comment: str
    suggestion: str = ""
    offset: int | None = None
    length: int = 0


class PassageChange(BaseModel):
    offset: int
    before: str
    after: str
    reasons: list[str]
    by: Literal["claude", "style_model", "rule"]


class Round(BaseModel):
    index: int
    version: int | None = None
    gates: list[GateResult] = Field(default_factory=list)
    findings: list[AutopilotFinding] = Field(default_factory=list)
    penalty: float = 0
    changes: list[PassageChange] = Field(default_factory=list)
    # Findings that cannot be fixed by a passage rewrite (no anchor in the text)
    open_notes: list[str] = Field(default_factory=list)
    # Running total of the run's cost at the end of this round (incl. its rewrites)
    cost_usd: float = 0
    # M27: what this round alone cost, when it ran, and the version its rewrites produced
    # (diff `version` -> `rewrite_version` shows what the round changed); old logs: defaults
    cost_delta_usd: float = 0
    started_at: datetime | None = None
    finished_at: datetime | None = None
    rewrite_version: int | None = None


class AutopilotRun(BaseModel):
    chapter: int
    status: RunStatus
    step: Step = "check"
    stop_reason: StopReason | None = None
    error: dict | None = None
    start_version: int | None = None
    end_version: int | None = None
    best_round: int | None = None
    rounds: list[Round] = Field(default_factory=list)
    cost_usd: float = 0
    # M27: cost of the draft written before round 1 (0 when the chapter had text)
    draft_cost_usd: float = 0
    max_cost_usd: float = 0
    max_iterations: int = 0
    started_at: datetime
    finished_at: datetime | None = None


class AutopilotState(BaseModel):
    """Status of the last run of a chapter (None if there was none)."""

    run: AutopilotRun | None


class AutopilotEstimate(BaseModel):
    draft_usd: float
    review_usd: float
    passage_usd: float
    typical_usd: float
    max_usd: float
    budget: Budget
    exceeds_budget: bool
