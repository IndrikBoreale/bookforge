"""Copies chapters from one version of a book to the other (M31), whichever way.

The chapters of the target are replaced, with everything `reset.CHAPTER_ROWS` lists and their
files. Written by SQL past the stores, which lock the shared chapters of a variant. Both
databases have the current schema, and the same ID means the same row in every version, so
only references to Story Bible entries may need another ID (`ids`)."""

import logging
import sqlite3
from collections.abc import Collection, Iterable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from app import jsonfile, story_data
from app.content_notes.models import StoredNotes
from app.variants.reset import CHAPTER_ROWS

NOTES_FILE = "content_notes.json"
# Files of one chapter; the number is in the name
CHAPTER_FILES = (("chapters", "*.md"), ("craft", "chapter-*.json"))
QUESTIONS = "chapter_questions"
# Columns with IDs of Story Bible entries. A row that needs an entry the target does not have
# is left out; an answered question stays without its entry.
ENTRY_COLUMNS = {
    table: columns for table, columns in story_data.ENTRIES.items() if table in CHAPTER_ROWS
}

log = logging.getLogger(__name__)

type EntryIds = Mapping[int, int | None]


# --- Rows ---------------------------------------------------------------------------


def _marks(values: Collection) -> str:
    return ", ".join("?" * len(values))


def insert(target: sqlite3.Connection, table: str, rows: Iterable[Mapping]) -> None:
    """A row that exists under another chapter (the author moved it) is replaced."""
    for row in rows:
        names = ", ".join(row.keys())
        target.execute(
            f"INSERT OR REPLACE INTO {table} ({names}) VALUES ({_marks(row)})", tuple(row.values())
        )


def _chapter_rows(
    conn: sqlite3.Connection, table: str, column: str, numbers: Collection[int]
) -> list[dict]:
    sql = f"SELECT * FROM {table} WHERE {column} IN ({_marks(numbers)})"
    return [dict(row) for row in conn.execute(sql, tuple(numbers))]


def _usable(entries: list[int | None]) -> bool:
    """Every entry exists, and no character has a relationship with themselves (two entries
    can be one in the target)."""
    return None not in entries and len(set(entries)) == len(entries)


def replace_rows(
    source: sqlite3.Connection,
    target: sqlite3.Connection,
    table: str,
    column: str,
    numbers: Collection[int],
    ids: EntryIds | None = None,
) -> None:
    rows = _chapter_rows(source, table, column, numbers)
    if columns := ENTRY_COLUMNS.get(table):
        for row in rows:
            row.update({name: (ids or {}).get(row[name], row[name]) for name in columns})
        if table != QUESTIONS:
            rows = [row for row in rows if _usable([row[name] for name in columns])]
    target.execute(f"DELETE FROM {table} WHERE {column} IN ({_marks(numbers)})", tuple(numbers))
    insert(target, table, rows)


def copy_chapters(
    source: sqlite3.Connection,
    target: sqlite3.Connection,
    numbers: Collection[int],
    ids: EntryIds | None = None,
) -> None:
    """Chapters with their versions and every per-chapter table. An outline entry the source
    does not have stays in the target: a gap would break the outline's numbering."""
    replace_rows(source, target, "chapters", "number", numbers)
    for table, column in CHAPTER_ROWS.items():
        replace_rows(source, target, table, column, numbers, ids)
    insert(target, "outline_entries", _chapter_rows(source, "outline_entries", "number", numbers))


def used_entries(conn: sqlite3.Connection, numbers: Collection[int]) -> set[int]:
    """Story Bible entries (series entries negative) the chapters' rows refer to."""
    return {
        row[name]
        for table, names in ENTRY_COLUMNS.items()
        for row in _chapter_rows(conn, table, "chapter", numbers)
        for name in names
        if row[name] is not None
    }


def copy_findings(
    source: sqlite3.Connection, target: sqlite3.Connection, where: str, params: tuple
) -> None:
    """Replaces the findings `where` selects, with their fixes."""
    fixes = "SELECT f.* FROM issue_fixes f JOIN chapter_issues ON chapter_issues.id = f.issue_id"
    found = source.execute(f"SELECT * FROM chapter_issues WHERE {where}", params).fetchall()
    fixed = source.execute(f"{fixes} WHERE {where}", params).fetchall()
    target.execute(f"DELETE FROM chapter_issues WHERE {where}", params)
    insert(target, "chapter_issues", map(dict, found))
    target.execute("DELETE FROM issue_fixes WHERE issue_id NOT IN (SELECT id FROM chapter_issues)")
    insert(target, "issue_fixes", map(dict, fixed))


# --- Files --------------------------------------------------------------------------


def chapter_of(path: Path) -> int:
    """`03-title.md` and `chapter-3.json` -> 3"""
    return int(path.stem.removeprefix("chapter-").split("-")[0])


def _files(folder: Path, numbers: Collection[int]) -> list[Path]:
    paths = (path for name, pattern in CHAPTER_FILES for path in (folder / name).glob(pattern))
    return [path for path in paths if chapter_of(path) in numbers]


def copy_files(source: Path, target: Path, numbers: Collection[int]) -> None:
    """The files and content ratings of the chapters."""
    for path in _files(target, numbers):
        jsonfile.retry(path.unlink)
    for path in _files(source, numbers):
        copy = target / path.relative_to(source)
        copy.parent.mkdir(exist_ok=True)
        jsonfile.copy(path, copy)
    theirs = jsonfile.read_model(source / NOTES_FILE, StoredNotes, StoredNotes()).ratings
    notes = jsonfile.read_model(target / NOTES_FILE, StoredNotes, StoredNotes())
    kept = {n: rating for n, rating in notes.ratings.items() if n not in numbers}
    ratings = kept | {n: rating for n, rating in theirs.items() if n in numbers}
    if ratings != notes.ratings:
        notes.ratings = dict(sorted(ratings.items()))
        jsonfile.write_model(target / NOTES_FILE, notes)


@contextmanager
def files_kept_on_error(folder: Path, numbers: Collection[int], *names: str) -> Iterator[None]:
    """Puts the chapters' files, the ratings and the files `names` back if the block fails.
    Wrap it around the open database, so that a failed commit counts too."""
    single = [folder / name for name in (NOTES_FILE, *names)]
    paths = [p for p in [*_files(folder, numbers), *single] if p.is_file()]
    before = {path: jsonfile.read_bytes(path) for path in paths}
    try:
        yield
    except BaseException:
        for path in {*_files(folder, numbers), *single} | before.keys():
            try:
                if path in before:
                    jsonfile.write_bytes(path, before[path])
                else:
                    jsonfile.retry(lambda path=path: path.unlink(missing_ok=True))
            except OSError:  # The others come back all the same; the block's error is raised
                log.exception("Could not put %s back", path)
        raise
