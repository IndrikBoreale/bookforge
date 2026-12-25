"""M27: server jobs for scene plans of every planned chapter and the whole-book review, and
the job list collector all server job kinds share (the book import uses it too)."""

from app.chapters import store as chapters
from app.costs.tracker import usage_context
from app.errors import bad_request
from app.jobs import runner
from app.jobs.registry import Entry, register_kind
from app.jobs.runner import JobHandle, ServerJob


def _without_scene_plan(slug: str) -> list[int]:
    return [
        c.number
        for c in chapters.list_chapters(slug)
        if c.status == "planned" and not c.beats.strip()
    ]


def start_scene_plans(slug: str) -> ServerJob:
    """Claude writes the scene plan of every planned chapter that has none, in order."""
    from app.generation import pipeline

    todo = _without_scene_plan(slug)
    if not todo:
        raise bad_request("jobs.no_scene_plans")

    def work(handle: JobHandle) -> None:
        for i, number in enumerate(todo):
            handle.step(phase=str(number), done=i)
            # The author may have written this plan since the job started
            if number not in _without_scene_plan(slug):
                continue
            with usage_context(chapter=number):
                pipeline.generate_beats(slug, number)
        handle.step(done=len(todo))

    return runner.start("scene_plans", slug, len(todo), "beats", work)


def start_book_review(slug: str, with_continuity: bool, batch: bool = False) -> ServerJob:
    """The whole-book review with a step per chapter check; the report is stored as before.
    `batch`: the logic check over the Batch API (half the price, may take hours)."""
    from app.book import review

    total = len([c for c in chapters.list_chapters(slug) if c.version_count])
    if not total:
        raise bad_request("book.no_text")

    def work(handle: JobHandle) -> None:
        review.run_review(
            slug,
            with_continuity,
            progress=lambda phase, done: handle.step(phase, done),
            batch=batch,
        )

    return runner.start("book_review", slug, total, "review", work)


def start_craft_reviews(slug: str) -> ServerJob:
    """Craft reviews of every chapter whose review is missing or stale, over the Batch API."""
    import time

    from app.book import review_batch
    from app.craft import batch

    total = len(batch.todo(slug))
    if not total:
        raise bad_request("craft.nothing_to_review")

    def work(handle: JobHandle) -> None:
        def wait() -> None:
            handle.step("batch", 0)
            time.sleep(review_batch.POLL_SECONDS)

        batch.run(slug, progress=lambda phase, done: handle.step(phase, done), wait=wait)

    return runner.start("craft_reviews", slug, total, "craft_batch", work)


def listed(kind: runner.ServerKind):
    """The job list collector of a server job kind: its last run per project."""

    def collect(project) -> list[Entry]:
        job = runner.get(kind, project.slug)
        if job is None:
            return []
        plans = kind == "scene_plans"
        running = job.status == "running"
        return [
            Entry(
                run=job.started_at.isoformat(),
                status=job.status,
                started_at=job.started_at,
                finished_at=job.finished_at,
                phase=None if plans else job.phase,
                done=job.done,
                total=job.total,
                chapter=int(job.phase) if plans and running and job.phase else None,
            )
        ]

    return collect


register_kind(
    "scene_plans",
    listed("scene_plans"),
    link=lambda slug, e: f"/projects/{slug}/chapters",
    cancel=lambda slug, e: f"/api/projects/{slug}/chapters/planning/beats/cancel",
)
register_kind(
    "book_review",
    listed("book_review"),
    link=lambda slug, e: f"/projects/{slug}/book",
    cancel=lambda slug, e: f"/api/projects/{slug}/book/review/job/cancel",
)
register_kind(
    "craft_reviews",
    listed("craft_reviews"),
    link=lambda slug, e: f"/projects/{slug}/book",
    cancel=lambda slug, e: f"/api/projects/{slug}/craft/job/cancel",
)
