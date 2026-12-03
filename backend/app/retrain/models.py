from typing import Literal

from pydantic import BaseModel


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
