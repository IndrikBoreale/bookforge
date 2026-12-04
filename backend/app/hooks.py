"""Feature hooks: work other features attach to an event without the event's owner listing
them. A feature registers at import time (its router imports it, see `app/main.py`):

    @on_chapter_approved
    def learn_safely(slug: str, number: int) -> None: ...

Hooks run one after another in a background task, in no guaranteed order and must not
depend on each other. A failing hook is logged and never stops the others or the event."""

from collections.abc import Callable

from app.llm.tasks import run_safely

type ChapterHook = Callable[[str, int], None]

_approved: list[ChapterHook] = []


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


def approval_hooks() -> list[str]:
    """Names of the registered hooks (for tests and debugging)."""
    return [f"{fn.__module__}.{fn.__name__}" for fn in _approved]
