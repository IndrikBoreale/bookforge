"""Feature hooks: work other features attach to an event without the event's owner listing
them. A feature registers at import time (its router imports it, see `app/main.py`):

    @on_chapter_approved
    def learn_safely(slug: str, number: int) -> None: ...

Approval hooks run one after another in a background task, in no guaranteed order and must
not depend on each other. A failing hook is logged and never stops the others or the event.

`@on_chapter_deleted` hooks remove a feature's per-chapter data when a chapter is deleted, so
a new chapter with the same number starts clean. They run right away, before the delete
returns, with the same rules."""

from collections.abc import Callable

from app.llm.tasks import run_safely

type ChapterHook = Callable[[str, int], None]

_approved: list[ChapterHook] = []
_deleted: list[ChapterHook] = []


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


def chapter_deleted(slug: str, number: int) -> None:
    for fn in list(_deleted):
        run_safely(
            lambda fn=fn: fn(slug, number),
            f"{fn.__module__}.{fn.__name__} failed after deleting chapter {number}",
        )


def approval_hooks() -> list[str]:
    """Names of the registered hooks (for tests and debugging)."""
    return [f"{fn.__module__}.{fn.__name__}" for fn in _approved]
