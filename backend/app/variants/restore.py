"""Restoring backups of a plot variant or of a book that has some (M31)."""

import sqlite3
from contextlib import closing
from pathlib import Path

from app import jsonfile
from app.backup import series_ids
from app.backup.layout import DB_FILE, SERIES_ENTRIES
from app.backup.models import Notice
from app.errors import conflict
from app.projects import store as projects
from app.projects.models import Project
from app.series import bible as series_bible
from app.series import store as series_store
from app.variants import guards, ranges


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


# --- Series entries ---------------------------------------------------------------


def map_series(folder: Path, variant: Project) -> list[Notice]:
    """Point the variant in `folder` at the entries it sees of its original's series here
    (#370). As long as this computer has neither the original nor a series that lists it,
    the archived entries stay in the folder and `map_waiting` finishes the work."""
    book = variant.variant_of
    archived = series_ids.read_entries(folder) if book else None
    if book is None or archived is None:
        return []
    series = series_store.find_series_of(book)
    if series is None and projects.stored(book) is None:
        return []
    # An original without a series cannot join one while it has variants: all entries the
    # variant has data for move into its own Bible.
    entries = series_bible.list_entities(series.slug) if series else []
    local = guards.seen_by(variant, entries)
    # Removed first: mapping twice would be worse than a mapping lost in a crash
    (folder / SERIES_ENTRIES).unlink()
    try:
        names = series_ids.map_entries(folder, archived, local, book, variant.slug)
    except BaseException:
        jsonfile.write_model(folder / SERIES_ENTRIES, archived)
        raise
    if not names:
        return []
    params = {"series": archived.title, "variant": variant.title, "names": ", ".join(names)}
    return [Notice(code="backup.variant_entries_copied", params=params)]


def map_waiting() -> list[Notice]:
    """After any restore: variants imported before their original or its series."""
    waiting = [
        v
        for v in projects.list_projects(variants=True)
        if v.variant_of and (projects.project_dir(v.slug) / SERIES_ENTRIES).is_file()
    ]
    return [notice for v in waiting for notice in map_series(projects.project_dir(v.slug), v)]
