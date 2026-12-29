"""The tasks that run through the queue, registered by each feature in its own module:

    register_task("script_analysis", run=lambda item: ..., link=lambda slug: f"/projects/{slug}/…")

`run` does the whole task in the queue's thread and may return a small result for the page.
`check` raises what makes the task impossible right now; it is asked when the author adds it.
A new kind also needs its name in `JobKind` and a `ui.job.kind.<kind>` label."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import get_args

from app.jobs.models import JobKind
from app.jobs.queue.models import QueuedTask


@dataclass(frozen=True)
class Task:
    run: Callable[[QueuedTask], dict | None]
    link: Callable[[str], str]
    check: Callable[[str], None]


_tasks: dict[str, Task] = {}


def register_task(
    kind: JobKind,
    run: Callable[[QueuedTask], dict | None],
    link: Callable[[str], str],
    check: Callable[[str], None] = lambda _slug: None,
) -> None:
    if kind not in get_args(JobKind):
        raise ValueError(f"Job kind {kind!r} is missing in JobKind (app/jobs/models.py)")
    _tasks[kind] = Task(run, link, check)


def get(kind: str) -> Task:
    return _tasks[kind]


def kinds() -> set[str]:
    return set(_tasks)
