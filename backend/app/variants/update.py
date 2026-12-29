"""Takes the chapters a plot variant shares with its original over again (M31), when the
original changed them after the branch. All or nothing: one transaction, and the files go
back if anything fails."""

import json
import sqlite3

from app.backup import series_ids
from app.backup.layout import DB_FILE
from app.bible import store as bible
from app.bible.models import Entity
from app.errors import conflict
from app.migrations import ID_RANGE, last_id
from app.projects import db as project_db
from app.projects import store as projects
from app.projects.models import Project
from app.series import beginning
from app.series import bible as series_bible
from app.series import store as series_store
from app.variants import guards, ranges, shared, transfer
from app.variants.compare import with_original
from app.variants.idle import LOCK, require_idle

# Findings about shared chapters only, one of them taken over
_FINDINGS = (
    "NOT EXISTS (SELECT 1 FROM json_each(chapter_issues.chapters) WHERE value >= ?)"
    " AND EXISTS (SELECT 1 FROM json_each(chapter_issues.chapters) WHERE value IN ({marks}))"
)


def update(slug: str) -> None:
    """`slug` is the variant. Nothing changed in the original: nothing happens."""
    with LOCK:
        variant, original = with_original(slug)
        require_idle(slug, original.slug)
        start = variant.branch_from or 1
        folder, source_folder = projects.project_dir(slug), projects.project_dir(original.slug)
        versions = [original.slug, *(v.slug for v in projects.variants_of(original.slug))]
        spare = ranges.next_range(projects.projects_root() / v / DB_FILE for v in versions)
        with project_db.connect(original.slug) as source:
            source.execute("BEGIN")  # one state of the original from here on
            changes = shared.changes(source, start, shared.store.load(slug))
            if waiting := [str(c.number) for c in changes if c.state != "ready"]:
                raise conflict("variants.shared_open", numbers=", ".join(waiting))
            numbers = [c.number for c in changes]
            if not numbers:
                return
            with (
                transfer.files_kept_on_error(folder, numbers, shared.SHARED_FILE),
                project_db.connect(slug) as target,
            ):
                target.execute("BEGIN IMMEDIATE")
                before = last_id(target) // ID_RANGE
                _copy(source, target, variant, numbers, start)
                # The original counts in a later range after it was restored from a backup;
                # with its rows here, the variant would hand out the same IDs next
                if last_id(target) // ID_RANGE != before:
                    ranges.assign(target, spare)
                transfer.copy_files(source_folder, folder, numbers)
                shared.store_at(folder, source, start)


def _copy(
    source: sqlite3.Connection,
    target: sqlite3.Connection,
    variant: Project,
    numbers: list[int],
    start: int,
) -> None:
    ids = _entry_ids(source, target, variant, transfer.used_entries(source, numbers))
    transfer.copy_chapters(source, target, numbers, ids)
    # A recap sums up every chapter up to its own
    through = range(numbers[0], start)
    transfer.replace_rows(source, target, "story_recaps", "through", through)
    where = _FINDINGS.format(marks=", ".join("?" * len(numbers)))
    transfer.copy_findings(source, target, where, (start, *numbers))


# --- Story Bible entries ------------------------------------------------------------


def _key(entry: Entity) -> tuple[str, str]:
    return entry.name.casefold(), entry.type


def _entry_ids(
    source: sqlite3.Connection, target: sqlite3.Connection, variant: Project, used: set[int]
) -> dict[int, int | None]:
    """What the copied rows call the entries the variant does not see under the same ID.

    An entry the original promoted to the series after the branch is still the variant's own.
    An entry the original added since joins the variant's Bible. One that was there at the
    branch was removed by the author and stays out (None)."""
    own = bible.entities.list(target)
    series = series_store.find_series_of(variant.slug)
    shared_entries = series_bible.list_entities(series.slug) if series else []
    seen = guards.seen_entries(variant.slug, shared_entries)
    taken = {n.casefold() for e in [*own, *seen] for n in [e.name, *e.aliases]}
    if series and variant.variant_of:
        # The original's own entry became one with that of the series; the variant still has its own
        mine = {_key(e) for e in own}
        held = beginning.held(series.slug, variant.variant_of)
        held = beginning.joined(held, shared_entries, bible.entities.list(source))
        seen = [e for e in seen if e.id not in held or _key(e) not in mine]
    known = {e.id for e in own} | {-e.id for e in seen}
    names = {_key(e): e.id for e in own} | {_key(e): -e.id for e in seen}
    theirs = {e.id: e for e in bible.entities.list(source)}
    promoted = {-e.id: e for e in shared_entries}

    ids: dict[int, int | None] = {}
    for entry_id in sorted(used - known):
        entry = theirs.get(entry_id) or promoted.get(entry_id)
        branched_at = variant.branched_at
        removed = entry_id > 0 and entry and branched_at and entry.created_at <= branched_at
        if entry and _key(entry) in names:
            ids[entry_id] = names[_key(entry)]
        elif entry is None or removed:
            ids[entry_id] = None
        elif entry_id > 0:
            _add(source, target, entry, taken)
        else:
            volumes, book = series.volumes, variant.variant_of
            copied = series_ids.copy_entries(target, [entry], taken, volumes, book, variant.slug)
            ids[entry_id] = copied[entry.id][0]
    return ids


def _add(
    source: sqlite3.Connection, target: sqlite3.Connection, entry: Entity, taken: set[str]
) -> None:
    """Copies an entry under its own ID, without names the variant uses for another one."""
    name = series_ids.free_name(entry.name, taken)
    aliases = [a for a in entry.aliases if a.casefold() not in taken]
    row = dict(source.execute("SELECT * FROM entities WHERE id = ?", (entry.id,)).fetchone())
    row |= {"name": name, "aliases": json.dumps(aliases, ensure_ascii=False)}
    transfer.insert(target, "entities", [row])
    taken |= {n.casefold() for n in [name, *aliases]}
