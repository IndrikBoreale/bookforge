"""Planning chapters ahead: once the script is analysed, the outline exists and the Story
Bible and timeline have content, every outline entry can become a planned chapter.
The scene plans are then generated chapter by chapter (POST .../{n}/beats)."""

from app.bible import store as bible
from app.chapters import store as chapters
from app.chapters.models import Chapter, ChapterCreate, PlanningStatus
from app.errors import conflict
from app.outline import store as outline_store
from app.outline.prompts import T as OUTLINE_T
from app.outline.sections import entry_text
from app.projects import store as projects
from app.script_review import service as script_review
from app.timeline import store as timeline


def _timeline_entries(slug: str, script_timeline: int) -> int:
    with timeline.connect(slug) as conn:
        anchors = conn.execute("SELECT COUNT(*) FROM chapter_timeline").fetchone()[0]
    return script_timeline + anchors


def status(slug: str) -> PlanningStatus:
    projects.get_project(slug)  # 404 for unknown projects
    review = script_review.get_review(slug)
    script_timeline = len(review.analysis.extraction.timeline) if review.analysis else 0
    entries = outline_store.get_outline(slug).entries
    confirmed = [e for e in bible.list_entities(slug) if e.status == "confirmed"]
    timeline_count = _timeline_entries(slug, script_timeline)
    missing = []
    if review.status != "ready":
        missing.append("script")
    if not entries:
        missing.append("outline")
    if not confirmed:
        missing.append("bible")
    if timeline_count == 0:
        missing.append("timeline")
    existing = {c.number for c in chapters.list_chapters(slug)}
    return PlanningStatus(
        script=review.status,
        outline_entries=len(entries),
        bible_entries=len(confirmed),
        timeline_entries=timeline_count,
        missing=missing,
        ready=not missing,
        unplanned=[e.number for e in entries if e.number not in existing],
    )


def plan_from_outline(slug: str) -> list[Chapter]:
    """Creates a planned chapter for every outline entry that has none yet. Title and
    notes come from the outline. Existing chapters are never changed."""
    project = projects.get_project(slug)
    if project.translation_of:
        raise conflict("translation.chapters_from_source")
    current = status(slug)
    if not current.ready:
        raise conflict("planning.not_ready", missing=", ".join(current.missing))
    t = OUTLINE_T[project.language]
    entries = outline_store.get_outline(slug).entries
    last = max((c.number for c in chapters.list_chapters(slug)), default=0)
    created = []
    # Chapters are numbered without gaps, so only entries after the last chapter are new.
    for entry in entries:
        if entry.number <= last:
            continue
        created.append(
            chapters.create_chapter(
                slug, ChapterCreate(title=entry.title[:200], brief=entry_text(entry, t))
            )
        )
    return created
