from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ActivityKind = Literal[
    "chapter_drafted",
    "chapter_approved",
    "check_done",
    "contradictions_found",
    "beta_report_done",
    "autopilot_finished",
    "autopilot_failed",
]


class ActivityEvent(BaseModel):
    id: int
    project: str
    project_title: str
    kind: ActivityKind
    chapter: int | None = None
    # Small kind-specific values for the UI text, e.g. {"count": 3} or {"version": 2}
    params: dict[str, int | str] = Field(default_factory=dict)
    created_at: datetime
