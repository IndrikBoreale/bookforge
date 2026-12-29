"""The review page of an imported book (M34): one look at all proposals, one click to accept them.
See docs/features/import-review.md. Only proposals are changed or deleted, never what the author
confirmed, and every step can be repeated: a second click finishes an interrupted run."""

import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.backup import auto as backup
from app.bible import store as bible
from app.bible.models import Entity, EntityCreate
from app.book_import import analysis, consolidate, into_series, merging, service
from app.book_import.review_models import (
    AcceptedEntry,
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


def require_imported(slug: str) -> None:
    if not projects.get_project(slug).imported:
        raise bad_request("book_import.not_imported")


def get(slug: str) -> ImportReview:
    require_imported(slug)
    read_at = datetime.now(UTC)
    # Before the rest: what an analysis that ends right now adds is then read again
    running = runner.is_running(KIND, slug)
    series = into_series.target(slug)
    found = analysis.load(slug)
    return ImportReview(
        read_at=read_at,
        running=running,
        in_series=series is not None,
        entries=analysis.entries(found, bible.list_entities(slug)),
        series_changes=analysis.series_changes(slug, found),
        analysed_at=found.created_at,
        analysis_error=found.error,
        can_analyse=not running and service.finished(slug) and bool(consolidate.parts(slug)),
        to_move=into_series.waiting(series, slug) if series else 0,
    )


def apply(slug: str, decision: ReviewDecision) -> ReviewResult:
    require_imported(slug)
    # A second click waits for the first and then finds nothing left to do
    with analysis.deciding:
        if runner.is_running(KIND, slug):
            raise conflict("book_import.running")
        found = analysis.load(slug)
        if decision.analysed_at != found.created_at:
            raise conflict("book_import.analysis_changed")
        series = into_series.target(slug)
        # A name that is taken is refused here, before anything happens
        plan = _plan(bible.list_entities(slug), decision, found)
        about_series = decision.accept_series or decision.reject_series
        moving = series and into_series.waiting(series, slug)
        if plan.accepted or plan.rejected or about_series or moving:
            backup.auto_backup_safely(slug)
        with writing(slug) as conn:
            entities = bible.entities.list(conn)
            plan = _plan(entities, decision, found)
            _change(conn, slug, plan)
        changes = into_series.move(series, slug) if series else SeriesChanges()
        described, turned_down, missed = _describe(slug, decision, found)
        changes.described += described
        return ReviewResult(
            accepted=len(plan.accepted) + len(described),
            rejected=len(plan.rejected) + turned_down,
            skipped=_skipped(entities, decision, plan) + missed,
            **changes.model_dump(),
        )


@dataclass
class Plan:
    """The proposals to confirm, as they are then, those that become part of one of them (its ID
    by theirs) and those to delete."""

    accepted: dict[int, EntityCreate] = field(default_factory=dict)
    merged: dict[int, int] = field(default_factory=dict)
    rejected: list[Entity] = field(default_factory=list)


def _change(conn: sqlite3.Connection, slug: str, plan: Plan) -> None:
    for entity in plan.rejected:
        bible.remove(conn, entity, remember_rejection=True)
    for gone, stays in plan.merged.items():
        merging.follow(conn, slug, gone, stays)
        bible.entities.delete(conn, gone)
    for entity_id, entity in plan.accepted.items():
        bible.entities.update(conn, entity_id, entity.model_dump())


def _describe(
    slug: str, decision: ReviewDecision, found: analysis.Analysis
) -> tuple[list[str], int, list[int]]:
    """The changes to entries of the series: the names of those described anew, how many were
    rejected, and the IDs of those somebody else changed meanwhile."""
    open_ = {c.id: c for c in analysis.series_changes(slug, found)}
    described, missed = [], []
    for choice in decision.accept_series:
        change = open_.get(choice.id)
        if change is None:
            missed.append(choice.id)
            continue
        text = change.description if choice.description is None else choice.description.strip()
        if into_series.describe_anew(slug, -change.id, change.before, text):
            described.append(change.name)
        else:
            missed.append(choice.id)
    decided = {c.id for c in decision.accept_series} | set(decision.reject_series)
    if done := [c for i, c in open_.items() if i in decided]:
        analysis.forget_series(slug, done)
    return described, len(open_.keys() & set(decision.reject_series)), missed


def _skipped(entities: list[Entity], decision: ReviewDecision, plan: Plan) -> list[int]:
    """What the author decided here for entries changed, confirmed or removed elsewhere."""
    status = {e.id: e.status for e in entities}
    rejected = {e.id for e in plan.rejected}
    edited = [c.id for c in decision.accept if c.model_dump(exclude_none=True).keys() - KEEPS]
    apart = [
        i
        for c in decision.accept
        for i in c.sources or []
        if i != c.id and i in status and i not in plan.merged
    ]
    return (
        [i for i in edited if status.get(i) != "proposed"]
        + apart
        + [i for i in decision.reject if i in status and i not in rejected]
    )


# What an accepted entry may say without being an edit
KEEPS = {"id", "sources"}


def _names(entity: EntityCreate | Entity) -> dict[str, str]:
    return {n.casefold(): n for n in [entity.name, *entity.aliases]}


def _joined(sources: list[Entity], entry: ReviewEntry) -> dict:
    """The proposals `sources` as one, described as on the page. The first one wins where only one
    can."""
    return {
        **sources[0].model_dump(),
        **entry.model_dump(include={"name", "aliases", "description", "first_chapter"}),
        "attributes": {k: v for e in reversed(sources) for k, v in e.attributes.items()},
        "always_include": any(e.always_include for e in sources),
        "voice": next((e.voice for e in sources if not e.voice.empty), sources[0].voice),
    }


def _plan(entities: list[Entity], decision: ReviewDecision, found: analysis.Analysis) -> Plan:
    """What is gone or confirmed by now is left out. A new name must be free among the entries
    that stay; one of the series is fine, `into_series` brings the two together."""
    open_ = {e.id: e for e in entities if e.status == "proposed"}
    shown = {e.id: e for e in analysis.entries(found, entities) if e.analysed}
    plan = Plan()
    decided = {c.id for c in decision.accept} | set(decision.reject)

    def values(choice: AcceptedEntry) -> dict:
        entry = shown.get(choice.id)
        if choice.sources is None or entry is None:
            return open_[choice.id].model_dump()
        others = [e.id for e in entry.merged_from if e.id != entry.id]
        if not {entry.id, *others} <= {choice.id, *choice.sources} or decided & set(others):
            return open_[choice.id].model_dump()
        plan.merged |= dict.fromkeys(others, entry.id)
        return _joined([open_[i] for i in [entry.id, *others]], entry)

    for choice in decision.accept:
        if choice.id in open_:
            edits = choice.model_dump(exclude_none=True, exclude=KEEPS)
            plan.accepted[choice.id] = EntityCreate.model_validate(
                {**values(choice), **edits, "status": "confirmed"}
            )
    # Deselected at first, or by the author, but as it was then
    since = decision.read_at
    plan.rejected = [
        open_[i]
        for i in set(decision.reject)
        if i in open_ and i not in plan.accepted and not (since and open_[i].updated_at > since)
    ]
    gone = {e.id for e in plan.rejected} | plan.merged.keys()
    staying = {e.id: plan.accepted.get(e.id, e) for e in entities if e.id not in gone}
    for entity_id, entity in plan.accepted.items():
        new = {k: n for k, n in _names(entity).items() if k not in _names(open_[entity_id])}
        for other_id, other in staying.items():
            taken = new.keys() & _names(other).keys()
            if other_id != entity_id and taken:
                name = new[min(taken)]
                raise conflict(
                    "bible.name_conflict", name=name, entity=other.name, entity_id=other_id
                )
    return plan
