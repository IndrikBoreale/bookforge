"""Import of a translation whose original is a volume of a series: its glossary stores names of
series entries under their negative IDs, which the copy of the series here may have given to
other entries (#362).

A translation is never a volume, so its archive holds no series, only the list of its entries
(`series_entries.json`). Archives without it are mapped by the source name of each row."""

import sqlite3
from pathlib import Path

from app import jsonfile
from app.backup import series_ids
from app.backup.layout import DB_FILE, SERIES_ENTRIES
from app.backup.models import ArchivedEntries
from app.bible import store as volume_bible
from app.db import open_sqlite
from app.projects import store as projects
from app.projects.db import MIGRATIONS
from app.projects.models import Project
from app.series import bible as series_bible
from app.series import store as series_store
from app.series.models import SeriesEntity
from app.variants import guards

# Rows without an entry here are kept below this ID, which no series entry ever has: their
# names still help the translation, but belong to nobody.
_NOBODY = -(10**12)
# The IDs pass through this range, so swapped ones never meet
_OFFSET = 10**15


def _new_ids(
    rows: list[sqlite3.Row],
    archived: list[SeriesEntity],
    local: list[SeriesEntity],
    own: dict[tuple[str, str], int],
) -> dict[int, int]:
    """New ID for each row with a negative one: the same entry of the series here, else one
    with the same name and type in the series or (`own`) in the original's own Bible."""
    series_rows = [r for r in rows if r["source_id"] < 0]
    matched = {-old: -new for old, new in series_ids.match(archived, local).items()}
    names = {-e.id: (e.name.casefold(), e.type) for e in archived}
    here = {**own, **{(e.name.casefold(), e.type): -e.id for e in local}}
    result = {
        r["source_id"]: matched[r["source_id"]] for r in series_rows if r["source_id"] in matched
    }
    used = {r["source_id"] for r in rows if r["source_id"] > 0} | set(result.values())
    for number, row in enumerate(series_rows, start=1):
        old = row["source_id"]
        if old in result:
            continue
        keys = [(row["source_name"].casefold(), row["type"])]
        taken = used
        if old in names:
            # What is another entry of the archive is not this one, even if it has its name now
            keys, taken = [names[old], *keys], used | set(matched.values())
        found = next((here[k] for k in keys if k in here and here[k] not in taken), None)
        result[old] = _NOBODY - number if found is None else found
        used.add(result[old])
    return result


def _rewrite(conn: sqlite3.Connection, ids: dict[int, int]) -> None:
    conn.execute("UPDATE glossary SET source_id = source_id - ? WHERE source_id < 0", (_OFFSET,))
    conn.executemany(
        "UPDATE glossary SET source_id = ? WHERE source_id = ?",
        [(new, old - _OFFSET) for old, new in ids.items()],
    )


def map_glossary(folder: Path, translation: Project) -> None:
    """Point the glossary of the translation in `folder` at the entries its original sees here.
    Without the original the list of archived entries stays in the folder, and `map_waiting`
    finishes the work."""
    source = translation.translation_of
    if source is None or not (folder / DB_FILE).is_file():
        return
    archived = series_ids.read_entries(folder)
    with open_sqlite(folder / DB_FILE, MIGRATIONS) as conn:
        rows = conn.execute("SELECT source_id, type, source_name FROM glossary").fetchall()
    if not any(r["source_id"] < 0 for r in rows):
        (folder / SERIES_ENTRIES).unlink(missing_ok=True)
        return
    # An empty list for archives written before #362
    archived = archived or ArchivedEntries(title="", volumes=[], entries=[])
    if projects.stored(source) is None:
        jsonfile.write_model(folder / SERIES_ENTRIES, archived)
        return
    series = series_store.find_series_of(source)
    entries = series_bible.list_entities(series.slug) if series else []
    local = guards.seen_entries(source, entries)
    own = {(e.name.casefold(), e.type): e.id for e in volume_bible.list_entities(source)}
    ids = _new_ids(rows, archived.entries, local, own)
    # Removed first: mapping twice would be worse than a mapping lost in a crash
    (folder / SERIES_ENTRIES).unlink(missing_ok=True)
    try:
        with open_sqlite(folder / DB_FILE, MIGRATIONS) as conn:
            _rewrite(conn, ids)
    except BaseException:
        jsonfile.write_model(folder / SERIES_ENTRIES, archived)
        raise


def map_waiting() -> None:
    """After any restore: translations imported before their original."""
    for project in projects.list_projects():
        folder = projects.project_dir(project.slug)
        if project.translation_of and (folder / SERIES_ENTRIES).is_file():
            map_glossary(folder, project)
