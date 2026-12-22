"""Plot variants (M31) for tests: a copy of a project that knows its original."""

import shutil
from datetime import UTC, datetime

from app.projects import store as projects
from app.projects.models import Project
from app.series.db import connect


def make_variant(original: str, slug: str = "variante", branch_from: int = 2) -> Project:
    root = projects.projects_root()
    shutil.copytree(root / original, root / slug)
    source = projects.stored(original)
    projects.replace_project(
        source.model_copy(
            update={
                "slug": slug,
                "title": "Variante",
                "variant_of": original,
                "branch_from": branch_from,
                "branched_at": datetime.now(UTC),
            }
        )
    )
    return projects.get_project(slug)


def series_dump(series: str) -> list[str]:
    """The whole series database, to show that nothing wrote to it."""
    with connect(series) as conn:
        return list(conn.iterdump())
