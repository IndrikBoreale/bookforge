"""The queue as features, routes and the job list see it."""

from app.costs import tracker
from app.jobs.models import Job
from app.jobs.queue import store, tasks, worker
from app.jobs.queue.models import QueuedTask
from app.jobs.sources import recent
from app.projects import store as projects


def add(kind: str, slug: str, chapter: int | None = None) -> QueuedTask:
    """The author starts a task: it runs at once if nothing is before it."""
    worker.prepare()
    projects.get_project(slug)
    # What is before it may still change whether it can run: then only its start tells
    if not store.active(slug):
        tasks.get(kind).check(slug)
    ctx = tracker.current()
    if tasks.get(kind).costs(slug):
        tracker.check_budget(ctx)
    worker.held()  # A hold ends with the last waiting task: this one must not inherit it
    item = store.add(kind, slug, chapter, ctx.action, ctx.budget_confirmed)
    worker.kick()
    return store.get(item.id)


def remove(item_id: int) -> None:
    worker.prepare()
    store.remove(item_id)


def reorder(ids: list[int]) -> None:
    worker.prepare()
    store.reorder(ids)


def resume() -> None:
    worker.prepare()
    worker.resume()


def held() -> str | None:
    return worker.held()


def _listed(item: QueuedTask) -> bool:
    # The author may have been away: what went wrong stays until it is seen
    return item.status in ("waiting", "failed", "interrupted") or recent(
        item.status, item.finished_at
    )


def jobs() -> list[Job]:
    """The queue for the job list. Ended items that are no longer listed are deleted."""
    worker.prepare()
    items = store.all_items()
    if not items:
        return []
    titles = {p.slug: p.title for p in projects.readable_projects(variants=True)}
    found, old, place = [], [], 0
    for item in items:
        if not _listed(item) or (item.status != "running" and worker.gone(item)):
            old.append(item.id)
            continue
        if item.project not in titles or item.kind not in tasks.kinds():
            continue
        if item.status == "waiting":
            place += 1
        found.append(
            Job(
                id=f"{item.kind}:{item.project}:queue-{item.id}",
                kind=item.kind,
                project=item.project,
                project_title=titles[item.project],
                chapter=item.chapter,
                status=item.status,
                started_at=item.started_at or item.created_at,
                finished_at=item.finished_at,
                link=tasks.get(item.kind).link(item.project),
                queue_id=item.id,
                place=place if item.status == "waiting" else None,
                result=item.result,
                error=item.error,
            )
        )
    if old:
        store.discard(old)
    return found


def busy(slug: str) -> bool:
    """Something runs for the project or may start at any moment."""
    worker.prepare()
    return bool(store.active(slug))


def forget(slug: str) -> None:
    """The project is gone; another one may get its name."""
    store.discard([item.id for item in store.all_items() if item.project == slug])
