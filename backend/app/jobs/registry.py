"""The job kinds of the job list (M27), registered by each feature in its own module:

    register_kind("translation", collect=_listed, link=lambda slug, e: f"/projects/{slug}/...")

`collect(project)` returns the feature's runs as `Entry` (project kinds) or `collect(None)`
the global ones (`scope="global"`); `link` gives the frontend route of a run, `cancel` the
POST path that stops a running one (None: it cannot be stopped). `jobs/sources.py` turns the
entries into `Job`s. A new kind also needs its name in `JobKind` (the OpenAPI type) and a
`ui.job.kind.<kind>` label; `tests/test_jobs_registry.py` checks both.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, get_args

from app.jobs.models import JobKind, JobStatus
from app.projects.models import Project


@dataclass
class Entry:
    """One run as its feature reports it; the registry adds id, project, link and cancel."""

    run: str  # stable per run within kind and project, part of the job id
    status: JobStatus
    started_at: datetime
    finished_at: datetime | None = None
    phase: str | None = None
    done: int = 0
    total: int = 0
    chapter: int | None = None
    cancellable: bool = True  # False e.g. while a stop is already under way


type Route = Callable[[str | None, Entry], str]


@dataclass(frozen=True)
class Kind:
    name: JobKind
    collect: Callable[[Project | None], list[Entry]]
    link: Route
    cancel: Route | None = None
    scope: Literal["project", "global"] = "project"


_kinds: dict[str, Kind] = {}


def register_kind(
    kind: JobKind,
    collect: Callable[[Project | None], list[Entry]],
    link: Route,
    cancel: Route | None = None,
    scope: Literal["project", "global"] = "project",
) -> None:
    if kind not in get_args(JobKind):
        raise ValueError(f"Job kind {kind!r} is missing in JobKind (app/jobs/models.py)")
    _kinds[kind] = Kind(kind, collect, link, cancel, scope)


def kinds() -> list[Kind]:
    return list(_kinds.values())
