"""Import of a translation whose original is a volume of a series: its glossary stores names of
series entries under their negative IDs, which the copy of the series here may have given to
other entries (#362).

A translation is never a volume, so its archive holds no series, only the list of its entries
(`series_entries.json`). Archives without it are mapped by the source name of each row.

The import of the original can leave the translations here without their entries as well
(`map_translations`, #498)."""

import logging
import sqlite3
from pathlib import Path

from app import jsonfile
from app.backup import series_ids
from app.backup.layout import DB_FILE, SERIES_ENTRIES
from app.backup.models import ArchivedEntries
from app.bible import store as volume_bible
from app.bible.models import Entity
from app.db import open_sqlite
from app.projects import store as projects
from app.projects.db import MIGRATIONS
from app.projects.models import Project
from app.series import bible as series_bible
from app.series import glossary as series_glossary
from app.series import store as series_store
from app.series.models import SeriesEntity
from app.variants import guards

log = logging.getLogger(__name__)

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
    """All at once; the old and new ones may overlap."""
    move = "UPDATE glossary SET source_id = ? WHERE source_id = ?"
    conn.executemany(move, [(old - _OFFSET, old) for old in ids])
    conn.executemany(move, [(new, old - _OFFSET) for old, new in ids.items()])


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


def own_entries(slug: str) -> dict[int, Entity]:
    """What an import is about to replace, for `map_translations`. The import may be there to
    repair a project that cannot be read, so that is no reason to refuse it."""
    if not (projects.projects_root() / slug / projects.PROJECT_FILE).is_file():
        return {}
    try:
        return {e.id: e for e in volume_bible.list_entities(slug)}
    except Exception:
        log.exception("The entries of %s could not be read before it is replaced", slug)
        return {}


def map_translations(source: str, before: dict[int, Entity]) -> None:
    """The volume `source` was imported. While it was not in its series, the glossaries of its
    translations belonged to its own copies of the entries (`before`), which are gone now. A row
    whose entry is not there any more goes to the one with its name and type; one that matches
    nothing stays as it is."""
    own = {e.id: e for e in volume_bible.list_entities(source)}
    series = series_store.find_series_of(source)
    entries = {-e.id: e for e in (series_bible.list_entities(series.slug) if series else [])}
    here = {(e.name.casefold(), e.type): i for i, e in [*own.items(), *entries.items()]}

    def is_there(number: int, key: tuple[str, str]) -> bool:
        """The same number with another creation time is another entry. Without the old project,
        it is one if the series has an entry with the name and type of the row, but not `own`."""
        if number not in own:
            return number in entries
        e = own[number]
        if number in before:
            return before[number].created_at == e.created_at
        return key == (e.name.casefold(), e.type) or here.get(key, 0) >= 0

    for translation in projects.list_projects():
        folder = projects.project_dir(translation.slug)
        if translation.translation_of != source or (folder / SERIES_ENTRIES).is_file():
            continue
        with open_sqlite(folder / DB_FILE, MIGRATIONS) as conn:
            rows = conn.execute("SELECT source_id, type, source_name FROM glossary").fetchall()
            keys = {r["source_id"]: (r["source_name"].casefold(), r["type"]) for r in rows}
            lost = {i: key for i, key in keys.items() if not is_there(i, key)}
            ids = _found(lost, set(keys), here, before)
            _rewrite(conn, ids)
        for number in ids.values():
            series_glossary.share_new(source, translation.slug, number)


def _found(
    lost: dict[int, tuple[str, str]],
    rows: set[int],
    here: dict[tuple[str, str], int],
    before: dict[int, Entity],
) -> dict[int, int]:
    """New ID for each row in `lost` that has an entry `here`. What the entry was called last
    counts; the name in the glossary may be an older one, or that of another entry by now."""
    last = {i: (e.name.casefold(), e.type) for i, e in before.items()}
    ids = {i: here[last[i]] for i in lost if last.get(i) in here}
    for i, key in lost.items():
        if i not in ids and key in here and key not in last.values():
            ids[i] = here[key]
    # An entry has one row: one that is in the place already, or came first, stays there
    first = {new: old for old, new in reversed(ids.items())}
    ids = {old: new for new, old in first.items()}
    while taken := (rows - ids.keys()) & set(ids.values()):
        ids = {old: new for old, new in ids.items() if new not in taken}
    return ids
