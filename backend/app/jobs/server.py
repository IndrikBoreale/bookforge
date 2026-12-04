"""M27: the two server jobs: scene plans for every planned chapter, the whole-book review."""

from app.chapters import store as chapters
from app.costs.tracker import usage_context
from app.errors import bad_request
from app.jobs import runner
from app.jobs.runner import JobHandle, ServerJob


def start_scene_plans(slug: str) -> ServerJob:
    """Claude writes the scene plan of every planned chapter that has none, in order."""
    from app.generation import pipeline

    todo = [
        c.number
        for c in chapters.list_chapters(slug)
        if c.status == "planned" and not c.beats.strip()
    ]
    if not todo:
        raise bad_request("jobs.no_scene_plans")

    def work(handle: JobHandle) -> None:
        for i, number in enumerate(todo):
            handle.step(phase=str(number), done=i)
            with usage_context(chapter=number):
                pipeline.generate_beats(slug, number)
        handle.step(done=len(todo))

    return runner.start("scene_plans", slug, len(todo), "beats", work)


def start_book_review(slug: str, with_continuity: bool) -> ServerJob:
    """The whole-book review with a step per chapter check; the report is stored as before."""
    from app.book import review

    total = len([c for c in chapters.list_chapters(slug) if c.version_count])
    if not total:
        raise bad_request("book.no_text")

    def work(handle: JobHandle) -> None:
        review.run_review(
            slug, with_continuity, progress=lambda phase, done: handle.step(phase, done)
        )

    return runner.start("book_review", slug, total, "review", work)
