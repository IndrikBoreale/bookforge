"""The versions of a book (M31): the original and its plot variants."""

from app.chapters import store as chapters
from app.costs import tracker
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import Project
from app.variants import shared
from app.variants.adopt import adopt, preview
from app.variants.compare import comparison
from app.variants.create import create, last_branch
from app.variants.discard import discard
from app.variants.models import SharedChange, VariantInfo, VariantOverview
from app.variants.update import update

__all__ = [
    "adopt",
    "comparison",
    "create",
    "discard",
    "last_branch",
    "overview",
    "preview",
    "update",
]


def _info(variant: Project, costs: dict[str, float], changed: list[SharedChange]) -> VariantInfo:
    start = variant.branch_from or 1
    own = [c for c in chapters.list_chapters(variant.slug) if c.number >= start]
    return VariantInfo(
        slug=variant.slug,
        title=variant.title,
        branch_from=start,
        branched_at=variant.branched_at or variant.created_at,
        chapters=len(own),
        approved=sum(c.status == "approved" for c in own),
        words=sum(c.word_count for c in own),
        cost_usd=costs.get(variant.slug, 0.0),
        changed=changed,
    )


def overview(slug: str) -> VariantOverview:
    projects.get_project(slug)  # 404 for unknown projects
    book = projects.book_of(slug)
    original = projects.stored(book)
    costs = {row.key: row.cost_usd for row in tracker.project_usage(book).variants}
    variants = projects.variants_of(book)
    changed: dict[str, list[SharedChange]] = {}
    if original and variants:
        with connect(book) as conn:
            for v in variants:
                taken = shared.store.load(v.slug)
                changed[v.slug] = shared.changes(conn, v.branch_from or 1, taken)
    return VariantOverview(
        original=book,
        original_title=original.title if original else None,
        last_branch=last_branch(book) if original else 0,
        variants=[_info(v, costs, changed.get(v.slug, [])) for v in variants],
    )
