"""The review page of an imported book (M34): one look at all proposals, one click to accept them.
See docs/features/import-review.md. Only proposals are changed or deleted, never what the author
confirmed, and every step can be repeated: a second click finishes an interrupted run."""

import threading

from app.backup import auto as backup
from app.bible import store as bible
from app.bible.models import Entity, EntityCreate
from app.book_import import into_series
from app.book_import.review_models import (
    ImportReview,
    ReviewDecision,
    ReviewEntry,
    ReviewResult,
    SeriesChanges,
)
from app.book_import.service import KIND
from app.errors import bad_request, conflict
from app.jobs import runner
from app.projects import store as projects
from app.projects.db import writing

# A second click waits for the first and then finds nothing left to do
_accepting = threading.Lock()


def _require_imported(slug: str) -> None:
    if not projects.get_project(slug).imported:
        raise bad_request("book_import.not_imported")


def proposals(slug: str) -> list[Entity]:
    return [e for e in bible.list_entities(slug) if e.status == "proposed"]


def get(slug: str) -> ImportReview:
    _require_imported(slug)
    series = into_series.target(slug)
    return ImportReview(
        running=runner.is_running(KIND, slug),
        in_series=series is not None,
        entries=[ReviewEntry.model_validate(e.model_dump()) for e in proposals(slug)],
        to_move=into_series.waiting(series, slug) if series else 0,
    )


def apply(slug: str, decision: ReviewDecision) -> ReviewResult:
    _require_imported(slug)
    with _accepting:
        if runner.is_running(KIND, slug):
            raise conflict("book_import.running")
        series = into_series.target(slug)
        # A name that is taken is refused here, before anything happens
        accepted, rejected = _plan(bible.list_entities(slug), decision)
        if accepted or rejected or (series and into_series.waiting(series, slug)):
            backup.auto_backup_safely(slug)
        with writing(slug) as conn:
            entities = bible.entities.list(conn)
            accepted, rejected = _plan(entities, decision)
            for entity in rejected:
                bible.remove(conn, entity, remember_rejection=True)
            for entity_id, entity in accepted.items():
                bible.entities.update(conn, entity_id, entity.model_dump())
        changes = into_series.move(series, slug) if series else SeriesChanges()
        return ReviewResult(
            accepted=len(accepted),
            rejected=len(rejected),
            skipped=_skipped(entities, decision),
            **changes.model_dump(),
        )


def _skipped(entities: list[Entity], decision: ReviewDecision) -> list[int]:
    """What the author decided here for entries that were confirmed or removed elsewhere."""
    status = {e.id: e.status for e in entities}
    edited = [c.id for c in decision.accept if len(c.model_dump(exclude_none=True)) > 1]
    return [i for i in edited if status.get(i) != "proposed"] + [
        i for i in decision.reject if status.get(i) == "confirmed"
    ]


def _names(entity: EntityCreate | Entity) -> dict[str, str]:
    return {n.casefold(): n for n in [entity.name, *entity.aliases]}


def _plan(
    entities: list[Entity], decision: ReviewDecision
) -> tuple[dict[int, EntityCreate], list[Entity]]:
    """The proposals to confirm, as they are then, and those to delete. What is gone or confirmed
    by now is left out. A new name must be free among the entries that stay; one of the series is
    fine, `into_series` brings the two together."""
    open_ = {e.id: e for e in entities if e.status == "proposed"}
    accepted = {
        choice.id: EntityCreate.model_validate(
            {
                **open_[choice.id].model_dump(),
                **choice.model_dump(exclude_none=True, exclude={"id"}),
                "status": "confirmed",
            }
        )
        for choice in decision.accept
        if choice.id in open_
    }
    rejected = [open_[i] for i in set(decision.reject) if i in open_ and i not in accepted]
    gone = {e.id for e in rejected}
    staying = {e.id: accepted.get(e.id, e) for e in entities if e.id not in gone}
    for entity_id, entity in accepted.items():
        new = {k: n for k, n in _names(entity).items() if k not in _names(open_[entity_id])}
        if not new:
            continue
        for other_id, other in staying.items():
            taken = new.keys() & _names(other).keys()
            if other_id != entity_id and taken:
                name = new[min(taken)]
                raise conflict(
                    "bible.name_conflict", name=name, entity=other.name, entity_id=other_id
                )
    return accepted, rejected
