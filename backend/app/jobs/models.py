from datetime import datetime
from typing import Literal

from pydantic import BaseModel

JobKind = Literal[
    "autopilot",
    "beta_readers",
    "translation",
    "autofix",
    "retrain",
    "book_import",
    "scene_plans",
    "book_review",
    "craft_reviews",
    "content_notes",
    "writing",
]
# "interrupted": the app was restarted while the job ran (server jobs, autopilot, chapter text)
JobStatus = Literal["running", "done", "failed", "cancelled", "interrupted"]


class Job(BaseModel):
    """One long-running process, whatever feature runs it (M27)."""

    # Stable per run, e.g. "autopilot:my-book:3:2026-12-04T10:00:00+00:00"
    id: str
    kind: JobKind
    project: str | None = None
    project_title: str | None = None
    chapter: int | None = None
    status: JobStatus
    # Feature-specific step, translated in the UI (e.g. "review", "reactions", "training")
    phase: str | None = None
    done: int = 0
    total: int = 0
    started_at: datetime
    finished_at: datetime | None = None
    # Estimated seconds left; None when there is nothing to base it on
    eta_seconds: int | None = None
    # POST this path to stop the job; None when it cannot be stopped (Batch API jobs)
    cancel_path: str | None = None
    # Frontend route where the job's own view lives
    link: str


class JobList(BaseModel):
    """Running jobs first, then jobs that ended in the last minutes."""

    jobs: list[Job]
    # Number of the last recorded Claude call: when it changes, the shown costs are out of date
    last_call: int = 0
