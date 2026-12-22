"""The versions of a book (M31): the original and its plot variants."""

from app.chapters import store as chapters
from app.costs import tracker
from app.projects import store as projects
from app.projects.models import Project
from app.variants.compare import comparison
from app.variants.create import create, last_branch
from app.variants.models import VariantInfo, VariantOverview

__all__ = ["comparison", "create", "last_branch", "overview"]


def _info(variant: Project, costs: dict[str, float]) -> VariantInfo:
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
    )


def overview(slug: str) -> VariantOverview:
    projects.get_project(slug)  # 404 for unknown projects
    book = projects.book_of(slug)
    original = projects.stored(book)
    costs = {row.key: row.cost_usd for row in tracker.project_usage(book).variants}
    return VariantOverview(
        original=book,
        original_title=original.title if original else None,
        last_branch=last_branch(book) if original else 0,
        variants=[_info(v, costs) for v in projects.variants_of(book)],
    )
