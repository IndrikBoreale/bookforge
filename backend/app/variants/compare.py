"""A plot variant next to its original, chapter by chapter from the branch on (M31).

Reads both projects and writes nothing. The chapter number is the only pairing: the outline
can be reordered from the branch on."""

from app.chapters import store as chapters
from app.errors import bad_request, not_found
from app.outline import store as outline
from app.projects import store as projects
from app.projects.models import Project
from app.variants.models import PLAN_FIELDS, ComparedChapter, VariantComparison, VersionChapter


def _versions(slug: str, start: int) -> dict[int, VersionChapter]:
    """Outline entry and chapter of every number from `start` on that has at least one."""
    entries = {e.number: e for e in outline.get_outline(slug).entries if e.number >= start}
    written = {c.number: c for c in chapters.list_chapters(slug) if c.number >= start}
    result = {}
    for number in entries.keys() | written.keys():
        side = VersionChapter()
        if entry := entries.get(number):
            side = VersionChapter(**entry.model_dump(exclude={"number"}))
        if chapter := written.get(number):
            side.chapter_title = chapter.title
            side.brief = chapter.brief
            side.status = chapter.status
            side.words = chapter.word_count
        result[number] = side
    return result


def _plan(side: VersionChapter) -> dict:
    values = side.model_dump(include=set(PLAN_FIELDS))
    return {k: v.strip() if isinstance(v, str) else v for k, v in values.items()}


def _compared(
    number: int, original: VersionChapter | None, variant: VersionChapter | None
) -> ComparedChapter:
    changed = []
    if original and variant:
        a, b = _plan(original), _plan(variant)
        changed = [field for field in PLAN_FIELDS if a[field] != b[field]]
    return ComparedChapter(number=number, original=original, variant=variant, changed=changed)


def with_original(slug: str) -> tuple[Project, Project]:
    """The variant `slug` and its original, which has to be on this device."""
    project = projects.get_project(slug)
    if not project.variant_of:
        raise bad_request("variants.no_variant")
    original = projects.stored(project.variant_of)
    if original is None:
        raise not_found("variants.original_missing", slug=project.variant_of)
    return project, original


def comparison(slug: str) -> VariantComparison:
    """`slug` is the variant: it knows its original."""
    project, original = with_original(slug)
    start = project.branch_from or 1
    ours, theirs = _versions(original.slug, start), _versions(slug, start)
    return VariantComparison(
        original=original.slug,
        original_title=original.title,
        variant=slug,
        variant_title=project.title,
        branch_from=start,
        chapters=[
            _compared(n, ours.get(n), theirs.get(n)) for n in sorted(ours.keys() | theirs.keys())
        ],
    )
