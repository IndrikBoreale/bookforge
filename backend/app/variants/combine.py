"""Merges an adopted plot variant (M31) into a copy of its original: the table "Adopting" in
docs/features/variants.md. `source` is the variant, `target` the copy."""

import sqlite3
from collections.abc import Callable
from pathlib import Path

from app import jsonfile
from app.appendix.models import StoredAppendix
from app.audiobook.models import StoredAudiobook
from app.backup.series_ids import APPENDIX_FILE
from app.beta_readers.report import REPORT_FILE
from app.bible import store as volume_bible
from app.outline import trim
from app.projects.models import Project
from app.series import beginning
from app.series import bible as series_bible
from app.series import store as series_store
from app.variants import guards, merge, reset, transfer

AUDIOBOOK_FILE = "audiobook.json"
EDITOR_FILE = "editor_import.json"
_FINDINGS = "EXISTS (SELECT 1 FROM json_each(chapter_issues.chapters) WHERE value >= ?)"
# Tables with one row per key: the variant's join the original's, the same key is replaced
_MERGED_KEYS = ("ignored_issues", "rejected_names", "outline_meta")


def bible(
    source: sqlite3.Connection, target: sqlite3.Connection, variant: Project
) -> merge.MergedBible:
    start = variant.branch_from or 1
    series = series_store.find_series_of(variant.slug)
    entries = series_bible.list_entities(series.slug) if series else []
    seen = {e.id for e in guards.seen_by(variant, entries)}
    if series and variant.variant_of:  # Those became one with an entry the series had
        held = beginning.held(series.slug, variant.variant_of)
        seen -= beginning.joined(held, entries, volume_bible.entities.list(target))
    return merge.merge_bible(
        merge.read(target, "entities"),
        merge.read(source, "entities"),
        since(variant),
        start,
        used_before=transfer.used_entries(target, range(1, start)),
        used_from=transfer.used_entries(source, _numbers(source, start)),
        promoted=[e for e in entries if e.id not in seen],
    )


def since(variant: Project) -> merge.Since:
    return merge.Since(variant.branched_at or variant.created_at)


# --- Database -----------------------------------------------------------------------


def _numbers(conn: sqlite3.Connection, start: int) -> set[int]:
    """Every chapter from `start` on that has a row anywhere; a relationship can name one that
    does not exist yet."""
    columns = {"chapters": "number", **reset.CHAPTER_ROWS}
    return {
        row[0]
        for table, column in columns.items()
        for row in conn.execute(f"SELECT {column} FROM {table} WHERE {column} >= ?", (start,))
    }


def _replace_all(target: sqlite3.Connection, table: str, rows) -> None:
    rows = list(rows)
    target.execute(f"DELETE FROM {table}")
    transfer.insert(target, table, rows)


def database(
    source: sqlite3.Connection,
    target: sqlite3.Connection,
    variant: Project,
    merged: merge.MergedBible,
) -> None:
    start, branch = variant.branch_from or 1, since(variant)
    # First what refers to the chapters that go
    trim.trim_threads(target, start)
    trim.trim_setups(target, start, reset.last_written(target))
    threads = list(
        merge.merge_threads(
            merge.read(target, "plot_threads"), merge.read(source, "plot_threads"), branch, start
        )
    )
    known = {row["id"] for row in threads}
    ours, theirs = merge.read(target, "setups"), merge.read(source, "setups")
    _replace_all(target, "plot_threads", threads)
    _replace_all(target, "setups", merge.merge_setups(ours, theirs, branch, start, known))

    numbers = _numbers(source, start) | _numbers(target, start)
    target.execute("DELETE FROM outline_entries WHERE number >= ?", (start,))
    transfer.copy_chapters(source, target, numbers, merged.variant_ids)
    # Entries before the branch are the original's; the variant's only fill a gap, which would
    # break the numbering of its later ones
    planned = {row[0] for row in target.execute("SELECT number FROM outline_entries")}
    entries = source.execute("SELECT * FROM outline_entries").fetchall()
    transfer.insert(
        target, "outline_entries", [dict(e) for e in entries if e["number"] not in planned]
    )
    transfer.copy_findings(source, target, _FINDINGS, (start,))

    _replace_all(target, "entities", merged.rows)
    for table, columns in transfer.ENTRY_COLUMNS.items():
        for column in columns:
            target.executemany(
                f"UPDATE {table} SET {column} = ? WHERE {column} = ? AND chapter < ?",
                [(new, old, start) for old, new in merged.original_ids.items()],
            )
    personas = merge.merge_rows(
        merge.read(target, "beta_personas"), merge.read(source, "beta_personas"), branch
    )
    _replace_all(target, "beta_personas", [row for rows in personas for row in rows.values()])
    for table in _MERGED_KEYS:
        transfer.insert(target, table, map(dict, source.execute(f"SELECT * FROM {table}")))
    reports = source.execute("SELECT * FROM book_reports").fetchall()
    _replace_all(target, "book_reports", map(dict, reports))


# --- Files --------------------------------------------------------------------------


def files(source: Path, target: Path, start: int, merged: merge.MergedBible) -> None:
    transfer.copy_files(source, target, range(start, 10**6))
    for path in (target / "autopilot").glob("chapter-*.json"):
        if transfer.chapter_of(path) >= start:
            path.unlink()
    # Decided completely, and about the replaced chapters
    (target / EDITOR_FILE).unlink(missing_ok=True)
    report = target.joinpath(*REPORT_FILE)
    report.unlink(missing_ok=True)
    if source.joinpath(*REPORT_FILE).is_file():
        report.parent.mkdir(exist_ok=True)
        jsonfile.copy(source.joinpath(*REPORT_FILE), report)
    _merge_doc(source, target, APPENDIX_FILE, StoredAppendix, lambda a, b: _appendix(a, b, merged))
    _merge_doc(source, target, AUDIOBOOK_FILE, StoredAudiobook, _audiobook)


def _merge_doc[M: (StoredAppendix, StoredAudiobook)](
    source: Path, target: Path, name: str, model: type[M], combine: Callable[[M, M], M]
) -> None:
    ours = jsonfile.read_model(target / name, model, model())
    result = combine(ours, jsonfile.read_model(source / name, model, model()))
    if result != ours:
        jsonfile.write_model(target / name, result)


def _appendix(
    ours: StoredAppendix, theirs: StoredAppendix, merged: merge.MergedBible
) -> StoredAppendix:
    known = {row["id"] for row in merged.rows}

    def moved(ids, new: dict[int, int]) -> dict[int, int]:
        """Entry -> its ID in the merged Bible, without those that are gone."""
        found = {i: new.get(i, i) for i in ids}
        return {i: to for i, to in found.items() if to < 0 or to in known}

    mine, new = merged.original_ids, merged.variant_ids
    texts = {to: ours.texts[i] for i, to in moved(ours.texts, mine).items()}
    texts |= {to: theirs.texts[i] for i, to in moved(theirs.texts, new).items()}
    excluded = {*moved(ours.excluded, mine).values(), *moved(theirs.excluded, new).values()}
    return ours.model_copy(
        update={
            "texts": texts,
            "excluded": sorted(excluded),
            "previously": ours.previously or theirs.previously,
        }
    )


def _audiobook(ours: StoredAudiobook, theirs: StoredAudiobook) -> StoredAudiobook:
    lexicon = {e.term: e for e in [*ours.lexicon, *theirs.lexicon]}
    return ours.model_copy(
        update={"lexicon": list(lexicon.values()), "narrator": ours.narrator or theirs.narrator}
    )
