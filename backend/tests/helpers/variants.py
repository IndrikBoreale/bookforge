"""Plot variants (M31) for tests: a copy of a project that knows its original."""

import shutil
from datetime import UTC, datetime

from app.projects import store as projects
from app.projects.db import connect as project_connect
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


def rows(slug: str, sql: str, *params) -> list[tuple]:
    with project_connect(slug) as conn:
        return [tuple(r) for r in conn.execute(sql, params)]


def add_rows(slug: str, table: str, *items: dict) -> list[int]:
    """Rows of any table; the columns every table needs are filled in."""
    ids = []
    with project_connect(slug) as conn:
        names = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for item in items:
            stamps = {k: "2026-01-01" for k in ("created_at", "updated_at") if k in names}
            data = {**stamps, **item}
            marks = ", ".join("?" * len(data))
            sql = f"INSERT INTO {table} ({', '.join(data)}) VALUES ({marks})"
            ids.append(conn.execute(sql, tuple(data.values())).lastrowid)
    return ids
