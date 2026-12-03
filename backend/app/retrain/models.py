from typing import Literal

from pydantic import BaseModel, Field


class StyleModelVersion(BaseModel):
    id: str
    manual: bool
    active: bool
    trained_at: str | None = None
    train_examples: int | None = None
    base_model: str | None = None


class StyleModelVersions(BaseModel):
    active: str | None
    previous: str | None
    versions: list[StyleModelVersion]
    # Only set after activate/rollback: whether the running style server loaded the version.
    reloaded: bool | None = None


RunStatus = Literal[
    "waiting_gpu", "running", "cancelling", "swapped", "kept", "failed", "cancelled"
]


class RunResult(BaseModel):
    """Metrics of the held-out evaluation (`finetune/bookforge_ft/evaluate.py`)."""

    held_out: int
    loss_old: float
    loss_new: float
    improvement: float
    ci_low: float
    ci_high: float
    auc_old: float | None = None
    auc_new: float | None = None
    swap: bool
    reason: str


class StyleModelRun(BaseModel):
    id: str
    language: str
    genre: str
    mode: Literal["full", "incremental"]
    status: RunStatus
    # Phase written by retrain.py: starting, loading, training, evaluating, saving, done, ...
    phase: str | None = None
    progress: int = 0
    train_examples: int = 0
    result: RunResult | None = None
    error: str | None = None
    log_excerpt: str | None = None
    started_at: str
    finished_at: str | None = None


class RetrainStatus(BaseModel):
    # Error code why retraining is unavailable here (e.g. `retrain.no_wsl`), else None.
    unavailable: str | None
    run: StyleModelRun | None


RetrainMode = Literal["off", "propose", "automatic"]
_TIME = r"^([01]\d|2[0-3]):[0-5]\d$"


class RetrainSettings(BaseModel):
    """`data/style_retrain.json`. Modes are keyed `<lang>-<genre>`; a missing key is `propose`."""

    modes: dict[str, RetrainMode] = Field(default_factory=dict)
    window_start: str = Field(default="01:00", pattern=_TIME)
    window_end: str = Field(default="06:00", pattern=_TIME)
    idle_minutes: int = Field(default=30, ge=0, le=24 * 60)
    min_new_words: int = Field(default=10_000, ge=0)
    min_new_share: float = Field(default=0.2, ge=0, le=10)
    min_new_corrections: int = Field(default=150, ge=0)
    min_days: int = Field(default=7, ge=0, le=365)
    cost_cap_usd: float = Field(default=2.0, ge=0)

    def mode(self, language: str, genre: str) -> RetrainMode:
        return self.modes.get(f"{language}-{genre}", "propose")


class RetrainRecommendation(BaseModel):
    """New data since the active version compared with the thresholds (M22 trigger)."""

    language: str
    genre: str
    mode: RetrainMode
    recommended: bool
    # first_training, new_data, not_ready, not_enough_new_data, too_recent
    reason: str
    has_adapter: bool
    readiness: Literal["too_little", "first_try", "good"]
    new_words: int
    words_threshold: int
    new_corrections: int
    corrections_threshold: int
    last_trained_at: str | None = None
    next_possible_at: str | None = None
    # Passages without a cached neutral version and the Batch cost to create them
    new_passages: int = 0
    neutral_cost_usd: float = 0.0
    over_cost_cap: bool = False
