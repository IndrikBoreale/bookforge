"""Feature hooks: work other features attach to an event without the event's owner listing
them. A feature registers at import time (its router imports it, see `app/main.py`):

    @on_chapter_approved
    def learn_safely(slug: str, number: int) -> None: ...

Approval hooks run one after another in a background task, in no guaranteed order and must
not depend on each other. A failing hook is logged and never stops the others or the event.

`@on_chapter_deleted` hooks remove a feature's per-chapter data when a chapter is deleted, so
a new chapter with the same number starts clean. They run right away, before the delete
returns, with the same rules. `@on_approved_chapter_deleted` hooks run then too, but only if the
chapter had been approved: they take back what its approval hooks recorded about the book.

`@keeps_slug` registers a check whether a feature still has something under the slug of a project
that is gone or not on this device, so that no new project takes it over."""

import logging
from collections.abc import Callable

from app.llm.tasks import run_safely

type ChapterHook = Callable[[str, int], None]
type SlugCheck = Callable[[str], bool]

log = logging.getLogger(__name__)

_approved: list[ChapterHook] = []
_deleted: list[ChapterHook] = []
_approved_deleted: list[ChapterHook] = []
_slug_checks: list[SlugCheck] = []


def on_chapter_approved(fn: ChapterHook) -> ChapterHook:
    if fn not in _approved:
        _approved.append(fn)
    return fn


def chapter_approved(slug: str, number: int) -> None:
    for fn in list(_approved):
        run_safely(
            lambda fn=fn: fn(slug, number),
            f"{fn.__module__}.{fn.__name__} failed after approving chapter {number}",
        )


def on_chapter_deleted(fn: ChapterHook) -> ChapterHook:
    if fn not in _deleted:
        _deleted.append(fn)
    return fn


def on_approved_chapter_deleted(fn: ChapterHook) -> ChapterHook:
    if fn not in _approved_deleted:
        _approved_deleted.append(fn)
    return fn


def chapter_deleted(slug: str, number: int, *, was_approved: bool) -> None:
    for fn in [*_deleted, *(_approved_deleted if was_approved else [])]:
        run_safely(
            lambda fn=fn: fn(slug, number),
            f"{fn.__module__}.{fn.__name__} failed after deleting chapter {number}",
        )


def keeps_slug(fn: SlugCheck) -> SlugCheck:
    if fn not in _slug_checks:
        _slug_checks.append(fn)
    return fn


def slug_kept(slug: str) -> bool:
    """Whether a feature keeps something under `slug`, which no project may have. A failing
    check is logged and counts as no: it must not stop a new project."""
    for fn in list(_slug_checks):
        try:
            if fn(slug):
                return True
        except Exception:
            log.warning("%s.%s failed for %s", fn.__module__, fn.__name__, slug, exc_info=True)
    return False


def approval_hooks() -> list[str]:
    """Names of the registered hooks (for tests and debugging)."""
    return [f"{fn.__module__}.{fn.__name__}" for fn in _approved]
