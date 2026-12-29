from datetime import datetime

from pydantic import BaseModel

from app.jobs.models import JobKind, JobStatus


class QueuedTask(BaseModel):
    """One Claude task the author started; it runs when its turn comes."""

    id: int
    kind: JobKind
    project: str
    chapter: int | None = None
    status: JobStatus
    # Waiting items run in this order
    position: int
    # What its costs are booked to, as the request that added it
    action: str
    # The author agreed to exceed the project's budget, for this task only
    budget_confirmed: bool = False
    result: dict | None = None
    error: dict | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class QueueOrder(BaseModel):
    """IDs of waiting items in the order they should run."""

    ids: list[int]
