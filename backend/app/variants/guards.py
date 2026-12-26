"""What a plot variant may not do, and what a book may not do while it has variants (M31).

A variant is a project of its own that reads its original's series but never writes to it.
See docs/features/variants.md."""

from app.errors import bad_request, conflict
from app.projects import store as projects
from app.projects.models import Project
from app.series.models import SeriesEntity


def first_open(slug: str) -> int:
    """The first chapter a project may change: a variant shares those before its branch."""
    project = projects.stored(slug)
    return (project.branch_from or 1) if project and project.variant_of else 1


def require_open(slug: str, *chapters: int) -> None:
    """Refuses to change a chapter before the branch of a variant."""
    start = first_open(slug)
    if any(n < start for n in chapters):
        raise conflict("variants.before_branch", number=min(chapters), start=start)


def refuse_series_write(slug: str) -> None:
    if projects.is_variant(slug):
        raise conflict("variants.series_read_only")


def refuse_variant(project: Project, code: str) -> None:
    if project.variant_of:
        raise bad_request(code)


def require_no_variants(slug: str) -> None:
    """Joining or leaving a series would renumber the entries the variants refer to."""
    if projects.variants_of(slug):
        original = projects.stored(slug)  # None: the variant is here without it
        raise conflict("variants.exist", title=original.title if original else slug)


def seen_entries(slug: str, entries: list[SeriesEntity]) -> list[SeriesEntity]:
    """Without the entries the original promoted after the branch: the variant still has its
    own copy of them. Other projects see every entry."""
    project = projects.stored(slug)
    return seen_by(project, entries) if project else entries


def seen_by(project: Project, entries: list[SeriesEntity]) -> list[SeriesEntity]:
    """`seen_entries` for a project that is not in place yet (a restore)."""
    if project.variant_of is None or project.branched_at is None:
        return entries
    original, since = project.variant_of, project.branched_at
    return [e for e in entries if e.origin != original or e.created_at <= since]
