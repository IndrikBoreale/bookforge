"""Restoring backups of a plot variant or of a book that has some (M31)."""

import sqlite3
from contextlib import closing
from pathlib import Path

from app.backup.layout import DB_FILE
from app.backup.models import Notice
from app.errors import conflict
from app.projects import store as projects
from app.projects.models import Project
from app.variants import ranges


def check(project: Project) -> list[Notice]:
    """`project` as it is about to be restored. A variant never takes the place of a book
    that has variants, its own original above all: it would become a variant of itself."""
    original = project.variant_of
    if original is None:
        return []
    if project.slug == original or projects.variants_of(project.slug):
        raise conflict("backup.variant_over_original", slug=project.slug)
    if projects.stored(original) is None:
        return [Notice(code="backup.variant_original_missing", params={"slug": original})]
    return []


def renew_ids(database: Path, project: Project) -> None:
    """New rows of the restored version get IDs no other version uses: a copy of a variant is
    a second variant, and an older state would hand out numbers again that others hold."""
    book = project.variant_of or project.slug
    versions = {book, project.slug, *(v.slug for v in projects.variants_of(book))}
    if len(versions) == 1 or not database.is_file():
        return
    others = [projects.projects_root() / slug / DB_FILE for slug in versions]
    with closing(sqlite3.connect(database)) as conn, conn:
        ranges.assign(conn, ranges.next_range([database, *others]))
