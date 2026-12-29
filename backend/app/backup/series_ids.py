"""Import of a volume whose series already exists here: the copies of a series on two devices
may have given their entries different IDs, so what the volume stores for a series entry (its
negative ID) is moved to the ID the entry has here.

Works on the extracted archive, before it becomes the project. A plot variant (M31) is mapped
the same way to what it sees of its original's series, see `app.variants.restore`.
A volume imported under another name takes its entries along (`detach`)."""

import sqlite3
from pathlib import Path

from app import jsonfile, story_data
from app.appendix.models import StoredAppendix
from app.backup.layout import DB_FILE, SERIES_DB, SERIES_ENTRIES
from app.backup.models import ArchivedEntries, Notice
from app.bible import store as volume_bible
from app.db import open_sqlite
from app.errors import bad_request
from app.projects.db import MIGRATIONS
from app.series import bible as series_bible
from app.series import order
from app.series.db import MIGRATIONS as SERIES_MIGRATIONS
from app.series.models import Series, SeriesEntity

# Every column of project.db that holds IDs of series entries. A row whose entry the archive
# no longer knows either (the author deleted it) is dropped; an answered question is kept.
# The glossary of a translation holds such IDs too, see `app.backup.glossary_ids`.
QUESTIONS = ("chapter_questions", "entity_id")
COLUMNS = [
    (table, column)
    for table, columns in story_data.ENTRIES.items()
    if table not in (QUESTIONS[0], "glossary")
    for column in columns
]
APPENDIX_FILE = "appendix.json"
# Far below every real ID: the IDs pass through this range, so swapped ones never meet
_OFFSET = 10**12


def match(archived: list[SeriesEntity], local: list[SeriesEntity]) -> dict[int, int]:
    """Archived ID -> ID here. The same ID and creation time is the same entry, even if it was
    renamed since; otherwise name and type must be equal. A shared alias is not enough."""
    here = {e.id: e for e in local}
    found = {e.id: e.id for e in archived if e.id in here and here[e.id].created_at == e.created_at}
    free = {(e.name.casefold(), e.type): e.id for e in local if e.id not in found}
    for e in archived:
        key = (e.name.casefold(), e.type)
        if e.id not in found and key in free:
            found[e.id] = free[key]
    return found


def _used(conn: sqlite3.Connection, appendix: StoredAppendix) -> set[int]:
    """Series entries (positive IDs) the volume has data of the author for."""
    ids = {i for i in appendix.texts if i < 0}
    for table, column in COLUMNS:
        ids |= {r[0] for r in conn.execute(f"SELECT {column} FROM {table} WHERE {column} < 0")}
    return {-i for i in ids}


def free_name(name: str, taken: set[str]) -> str:
    result, number = name, 2
    while result.casefold() in taken:
        result = f"{name[:110]} ({number})"
        number += 1
    return result


def copy_entries(
    conn: sqlite3.Connection,
    entries: list[SeriesEntity],
    taken: set[str],
    volumes: list[str],
    book: str,
    slug: str,
) -> dict[int, tuple[int, str]]:
    """Put entries that do not exist here into the volume's own Bible, as the volume saw them,
    without names that are in use here. Archived ID -> own ID and name."""
    result = {}
    for entry in entries:
        data = series_bible.as_own(series_bible.as_seen(entry, volumes, book), slug)
        name = free_name(data.name, taken)
        aliases = [a for a in data.aliases if a.casefold() not in taken]
        created = volume_bible.entities.insert(
            conn, data.model_copy(update={"name": name, "aliases": aliases}).model_dump()
        )
        taken |= {n.casefold() for n in [name, *aliases]}
        result[entry.id] = (created.id, name)
    return result


def _rewrite(conn: sqlite3.Connection, ids: dict[int, int]) -> None:
    """Replace all IDs at once; the old and new ones may overlap."""
    conn.execute("CREATE TEMP TABLE new_ids (old INTEGER PRIMARY KEY, new INTEGER NOT NULL)")
    conn.executemany("INSERT INTO new_ids VALUES (?, ?)", ids.items())
    unknown = "{0} < 0 AND {0} NOT IN (SELECT old FROM new_ids)"
    for table, column in COLUMNS:
        conn.execute(f"DELETE FROM {table} WHERE {unknown.format(column)}")
    table, column = QUESTIONS
    conn.execute(f"UPDATE {table} SET {column} = NULL WHERE {unknown.format(column)}")
    for table, column in [*COLUMNS, QUESTIONS]:
        conn.execute(
            f"UPDATE {table} SET {column} = (SELECT new FROM new_ids WHERE old = {column}) - ?"
            f" WHERE {column} < 0",
            (_OFFSET,),
        )
        conn.execute(
            f"UPDATE {table} SET {column} = {column} + ? WHERE {column} < ?",
            (_OFFSET, -_OFFSET // 2),
        )
    conn.execute("DROP TABLE new_ids")


def read_entries(folder: Path) -> ArchivedEntries | None:
    """The series entries stored with a plot variant or a translation; None in archives written
    before #370 and #362."""
    try:
        return jsonfile.read_model(folder / SERIES_ENTRIES, ArchivedEntries, lenient=False)
    except ValueError:
        raise bad_request("backup.corrupt", path=SERIES_ENTRIES) from None


def map_entries(
    folder: Path,
    archived: ArchivedEntries,
    local: list[SeriesEntity],
    book: str,
    slug: str,
    keep: frozenset[int] = frozenset(),
) -> list[str]:
    """Point the project `slug` in `folder`, which reads the series as volume `book`, from the
    archived entries to the local ones. Entries missing here that it has data for are copied
    into its own Bible; returns their names. Those in `keep` are copied without data too, unless
    their name is taken. Changes everything or, on an error, nothing."""
    if not (folder / DB_FILE).is_file():
        return []
    appendix_path = folder / APPENDIX_FILE
    appendix = jsonfile.read_model(appendix_path, StoredAppendix) or StoredAppendix()
    matched = match(archived.entries, local)
    ids = {-old: -new for old, new in matched.items()}
    with open_sqlite(folder / DB_FILE, MIGRATIONS) as conn:
        used = _used(conn, appendix)
        own = volume_bible.entities.list(conn)
        taken = {n.casefold() for e in [*local, *own] for n in [e.name, *e.aliases]}
        missing = [
            e
            for e in archived.entries
            if e.id not in matched
            and (e.id in used or (e.id in keep and e.name.casefold() not in taken))
        ]
        copied = copy_entries(conn, missing, taken, archived.volumes, book, slug)
        ids |= {-old: new for old, (new, _) in copied.items()}
        _rewrite(conn, ids)
        if any(i < 0 for i in [*appendix.texts, *appendix.excluded]):
            appendix.texts = {
                ids.get(i, i): text for i, text in appendix.texts.items() if i > 0 or i in ids
            }
            appendix.excluded = sorted(
                ids.get(i, i) for i in appendix.excluded if i > 0 or i in ids
            )
            jsonfile.write_model(appendix_path, appendix)
    return [name for _, name in copied.values()]


def _archived_entries(series_folder: Path, archived: Series) -> ArchivedEntries:
    return ArchivedEntries(
        title=archived.title,
        volumes=archived.volumes,
        entries=series_bible.read_file(series_folder / SERIES_DB, archived.volumes),
    )


def joining(series_folder: Path, archived: Series, local: Series, slug: str) -> order.Joining:
    """What the archive says about the volume itself, for its series here (`local`). What a volume
    changed that is not in the list here counts as its own: here it went to a later one."""
    entries = _archived_entries(series_folder, archived).entries
    ids = match(entries, series_bible.list_entities(local.slug))
    number = archived.volumes.index(slug) + 1
    begins, described = {}, []
    for e in entries:
        if e.id not in ids:
            continue
        begins[ids[e.id]] = e.first_volume - number
        source = series_bible.as_seen(e, archived.volumes, slug).override_from
        if source == slug or source not in [None, *local.volumes]:
            [own] = [o for o in e.overrides if o.volume == source]
            described.append(
                order.Description(
                    entity_id=ids[e.id],
                    description=own.description,
                    attributes=own.attributes,
                    volumes=[o.volume for o in e.overrides],
                )
            )
    recap, held, describing = None, [], []
    if (series_folder / SERIES_DB).is_file():
        with open_sqlite(series_folder / SERIES_DB, SERIES_MIGRATIONS) as conn:
            recap = conn.execute(
                "SELECT * FROM volume_summaries WHERE volume = ?", (slug,)
            ).fetchone()
            rows = conn.execute(
                "SELECT entity_id, described FROM entity_holders WHERE volume = ?", (slug,)
            )
            for entity_id, only_described in rows:
                if entity_id in ids:
                    (describing if only_described else held).append(ids[entity_id])
    return order.Joining(
        volume=slug,
        begins=begins,
        last=number == len(archived.volumes),
        described=described,
        recap=order.Recap.model_validate(dict(recap)) if recap else None,
        held=held,
        describing=describing,
    )


def adopt(folder: Path, series_folder: Path, archived: Series, slug: str) -> list[Notice]:
    """Point the volume in `folder` at the entries of the local copy of its series."""
    entries = _archived_entries(series_folder, archived)
    names = map_entries(folder, entries, series_bible.list_entities(archived.slug), slug, slug)
    if not names:
        return []
    params = {"series": archived.title, "names": ", ".join(names)}
    return [Notice(code="backup.series_entries_copied", params=params)]


def detach(
    folder: Path, series_folder: Path, archived: Series, book: str, here: Series | None
) -> None:
    """The volume `book` in `folder` is imported under another slug (#363). As a standalone book
    it keeps the entries it could see, like a volume removed from its series. If it replaces a
    volume of the series `here`, it uses the entries of that series instead."""
    entries = _archived_entries(series_folder, archived)
    if here is not None:
        map_entries(folder, entries, series_bible.list_entities(here.slug), book, book)
        return
    number = archived.volumes.index(book) + 1
    visible = frozenset(e.id for e in entries.entries if e.first_volume <= number)
    map_entries(folder, entries, [], book, book, keep=visible)
