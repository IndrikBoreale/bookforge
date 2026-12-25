"""Adopts a plot variant (M31): its chapters from the branch on replace the original's.

Both versions are backed up, then the new state is built in a copy of the original in the
staging area and takes its place in one step. Until then nothing of the original changes;
after it, what is left (series, deleting the variant) can fail without undoing anything."""

import logging
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app import jsonfile
from app.backup import auto
from app.backup.layout import DB_FILE, SKIP_SUFFIXES, _staging_root
from app.backup.pack import _snapshot_db
from app.bible import store as bible
from app.chapters import store as chapters
from app.db import open_sqlite
from app.editor_import import service as editor_import
from app.errors import AppError, conflict
from app.llm.tasks import run_safely
from app.projects import db as project_db
from app.projects import store as projects
from app.projects.models import Project
from app.series import bible as series_bible
from app.series import store as series_store
from app.translation.projects import find_translation
from app.variants import combine, discard, merge, ranges, shared
from app.variants.compare import with_original
from app.variants.idle import LOCK, require_idle
from app.variants.models import AdoptedVariant, Adoption, AdoptionPreview, ReplacedChapter

log = logging.getLogger(__name__)

# The original while the new state takes its place: `<prefix><slug>.<random>`
REPLACED = "replaced-"


# --- Preview ------------------------------------------------------------------------


def _ready(slug: str) -> tuple[Project, Project]:
    """The variant and its original, if nothing stands in the way."""
    variant, original = with_original(slug)
    require_idle(slug, original.slug)
    for project in (original, variant):
        pending = editor_import.store.load(project.slug)
        if pending and any(c.status == "pending" for c in pending.chapters):
            raise conflict("variants.editor_import_pending", title=project.title)
    # The adopted chapters follow on them: neither a gap nor an unfinished chapter
    status = {c.number: c.status for c in chapters.list_chapters(original.slug)}
    before = range(1, variant.branch_from or 1)
    if waiting := [str(n) for n in before if status.get(n) != "approved"]:
        raise conflict("variants.shared_open", numbers=", ".join(waiting))
    return variant, original


def _summary(variant: Project, original: Project, merged: merge.MergedBible) -> dict:
    series = series_store.find_series_of(original.slug)
    joined = {-i for i in merged.variant_ids.values() if i < 0}
    start = variant.branch_from or 1
    translation = find_translation(original.slug)
    summary = Adoption(
        title=variant.title,
        original=original.slug,
        original_title=original.title,
        dropped=merged.dropped,
        joined=merged.joined,
        series_entries=[
            e.name
            for e in (series_bible.list_entities(series.slug) if series else [])
            if e.origin == original.slug and (e.first_chapter or 0) >= start and e.id not in joined
        ],
        translation=translation.title if translation else None,
    )
    return summary.model_dump()


def preview(slug: str) -> AdoptionPreview:
    variant, original = _ready(slug)
    start, since = variant.branch_from or 1, combine.since(variant)
    with project_db.connect(slug) as source, project_db.connect(original.slug) as target:
        merged = combine.bible(source, target, variant)
        changed = shared.changes(target, start, shared.store.load(slug))
    own = [c for c in chapters.list_chapters(slug) if c.number >= start]
    return AdoptionPreview(
        **_summary(variant, original, merged),
        branch_from=start,
        replaced=[
            ReplacedChapter(
                number=c.number,
                title=c.title,
                words=c.word_count,
                changed=c.updated_at > since.branch,
            )
            for c in chapters.list_chapters(original.slug)
            if c.number >= start
        ],
        chapters=len(own),
        approved=sum(c.status == "approved" for c in own),
        words=sum(c.word_count for c in own),
        shared_changed=[c.number for c in changed],
    )


# --- Adopting -----------------------------------------------------------------------


def adopt(slug: str) -> AdoptedVariant:
    with LOCK:
        variant, original = _ready(slug)
        versions = (original.slug, slug)
        for version in versions:
            discard.require_backup_outside(version)
        before = _files_state(versions)
        backups = [
            auto.backup_path(v, auto.create_backup(v, "pre-adopt", prune=False).name)
            for v in versions
        ]
        staging = _staging_root() / f"adopt-{uuid.uuid4().hex}"
        try:
            merged = _build(staging, variant, original)
            summary = _summary(variant, original, merged)
            # An edit in another window would be lost, and it is not in the backup
            if _files_state(versions) != before:
                raise conflict("variants.changed_meanwhile")
            # Deleted by the author meanwhile: there would be no way back
            if not all(path.is_file() for path in backups):
                raise conflict("variants.backup_gone")
            _swap(staging, original)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        not_promoted = _promote(original.slug, variant.branch_from or 1)
        kept = False
        try:
            discard.delete(variant)
        except AppError:
            kept = True
    return AdoptedVariant(
        **summary,
        backups=[str(path) for path in backups],
        not_promoted=not_promoted,
        variant_kept=kept,
    )


def _files_state(slugs: tuple[str, ...]) -> dict[Path, tuple[int, int]]:
    folders = [projects.project_dir(slug) for slug in slugs]
    paths = [p for f in folders for p in f.rglob("*") if not p.name.endswith(SKIP_SUFFIXES)]
    return {p: (s.st_mtime_ns, s.st_size) for p in paths if p.is_file() and (s := p.stat())}


def _build(staging: Path, variant: Project, original: Project) -> merge.MergedBible:
    """The adopted state of the original in `staging`."""
    folder, theirs = projects.project_dir(original.slug), projects.project_dir(variant.slug)
    skipped = shutil.ignore_patterns(DB_FILE, *(f"*{suffix}" for suffix in SKIP_SUFFIXES))
    shutil.copytree(folder, staging, ignore=skipped)
    _snapshot_db(folder / DB_FILE, staging / DB_FILE)
    versions = [original.slug, *(v.slug for v in projects.variants_of(original.slug))]
    databases = [projects.projects_root() / v / DB_FILE for v in versions]
    with (
        project_db.connect(variant.slug) as source,
        open_sqlite(staging / DB_FILE, project_db.MIGRATIONS) as target,
    ):
        source.execute("BEGIN")  # one state of the variant from here on
        merged = combine.bible(source, target, variant)
        combine.database(source, target, variant, merged)
        # Its rows would push the counters into the variant's range, which its backup continues
        ranges.assign(target, ranges.next_range(databases))
    combine.files(theirs, staging, variant.branch_from or 1, merged)
    stored = projects.stored(original.slug) or original
    stored = stored.model_copy(update={"updated_at": datetime.now(UTC)})
    jsonfile.write_yaml(staging / projects.PROJECT_FILE, stored.model_dump(mode="json"))
    return merged


def _swap(staging: Path, original: Project) -> None:
    folder = projects.project_dir(original.slug)
    old = _staging_root() / f"{REPLACED}{original.slug}.{uuid.uuid4().hex}"
    try:
        jsonfile.retry(lambda: folder.replace(old))
        try:
            jsonfile.retry(lambda: staging.replace(folder))
        except BaseException:
            old.replace(folder)
            raise
    except OSError:
        log.warning("Could not replace the project %s", original.slug, exc_info=True)
        raise conflict("variants.original_in_use", title=original.title) from None
    shutil.rmtree(old, ignore_errors=True)


def recover() -> None:
    """At the start: BookForge was stopped while an original was being replaced."""
    for old in _staging_root().glob(f"{REPLACED}*"):
        folder = projects.projects_root() / old.name.removeprefix(REPLACED).split(".")[0]
        if folder.exists():
            shutil.rmtree(old, ignore_errors=True)
        else:
            log.warning("Putting the project %s back in place", folder.name)
            old.replace(folder)


def _promote(slug: str, start: int) -> list[str]:
    """Confirmed entries of the approved chapters join the series, as after an approval.
    Returns those that could not."""
    if series_store.find_series_of(slug) is None:
        return []
    approved = {
        c.number
        for c in chapters.list_chapters(slug)
        if c.number >= start and c.status == "approved"
    }
    for number in sorted(approved):
        run_safely(
            lambda number=number: series_bible.promote_chapter(slug, number),
            f"Entries of chapter {number} could not join the series",
        )
    return [
        e.name
        for e in bible.list_entities(slug)
        if e.status == "confirmed" and e.first_chapter in approved
    ]
