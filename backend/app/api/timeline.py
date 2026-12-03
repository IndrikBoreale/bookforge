from fastapi import APIRouter, Response

from app.activity import service as activity
from app.chapters import store as chapters
from app.timeline import service, store
from app.timeline.models import (
    ChapterTimeline,
    EntityState,
    StateAsOf,
    StateCheckReport,
    StateCreate,
    StateUpdate,
    TimelineEntry,
    TimelineOverview,
    TimelineUpdate,
)

router = APIRouter(prefix="/api/projects/{slug}/timeline", tags=["timeline"])


def _chapter(slug: str, number: int) -> ChapterTimeline:
    chapter = chapters.get_chapter(slug, number)
    return ChapterTimeline(
        number=chapter.number,
        title=chapter.title,
        chapter_status=chapter.status,
        timeline=store.get_entry(slug, number),
        states=store.list_states(slug, number),
    )


@router.get("")
def overview(slug: str) -> TimelineOverview:
    return store.overview(slug)


@router.get("/state")
def state_as_of(slug: str, chapter: int) -> StateAsOf:
    """State of all entities at the end of a chapter (0 = start of the book)."""
    return store.state_as_of(slug, chapter)


@router.get("/{number}")
def get_chapter(slug: str, number: int) -> ChapterTimeline:
    return _chapter(slug, number)


@router.put("/{number}")
def set_entry(slug: str, number: int, data: TimelineUpdate) -> TimelineEntry:
    return store.set_entry(slug, number, data)


@router.delete("/{number}", status_code=204)
def delete_entry(slug: str, number: int) -> Response:
    store.delete_entry(slug, number)
    return Response(status_code=204)


@router.post("/{number}/propose")
def propose(slug: str, number: int) -> ChapterTimeline:
    chapters.get_chapter(slug, number)
    service.propose(slug, number)
    return _chapter(slug, number)


@router.post("/{number}/confirm")
def confirm(slug: str, number: int) -> ChapterTimeline:
    store.confirm_chapter(slug, number)
    return _chapter(slug, number)


@router.post("/{number}/check")
def check(slug: str, number: int) -> StateCheckReport:
    chapters.get_chapter(slug, number)
    report = service.check(slug, number)
    if report.conflicts:
        activity.record(slug, "contradictions_found", number, count=len(report.conflicts))
    return report


@router.post("/{number}/states", status_code=201)
def create_state(slug: str, number: int, data: StateCreate) -> EntityState:
    return store.create_state(slug, number, data)


@router.patch("/states/{state_id}")
def update_state(slug: str, state_id: int, data: StateUpdate) -> EntityState:
    return store.update_state(slug, state_id, data)


@router.delete("/states/{state_id}", status_code=204)
def delete_state(slug: str, state_id: int) -> Response:
    store.delete_state(slug, state_id)
    return Response(status_code=204)
