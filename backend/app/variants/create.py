"""Creates a plot variant (M31): a project folder of its own with the chapters before the
branch as they are and everything from the branch on back to the plan.

Only what is named here is copied. Nothing with a batch ID is: two projects polling one batch
would book it twice. The folder is built in the staging area and moved into place, so a crash
leaves no half variant. See docs/features/variants.md."""

import shutil
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app import jsonfile
from app.backup.layout import DB_FILE, SKIP_SUFFIXES, _staging_root
from app.backup.pack import _snapshot_db
from app.backup.read import require_short_paths
from app.chapters import store as chapters
from app.content_notes.models import StoredNotes
from app.costs import tracker
from app.db import open_sqlite
from app.errors import bad_request
from app.projects import store as projects
from app.projects.db import MIGRATIONS
from app.projects.models import Project
from app.variants import guards, ranges, reset, shared, transfer
from app.variants.models import VariantCreate

FOLDERS = (projects.SCRIPT_DIR,)
FILES = (
    "script_review.json",
    "script_timeline.json",
    "prefill.json",
    "appendix.json",
    "audiobook.json",
    "autopilot/settings.json",
)

_lock = threading.Lock()


def last_branch(slug: str) -> int:
    """The latest chapter a variant may start at: all chapters before it are approved."""
    number = 1
    for chapter in chapters.list_chapters(slug):
        if chapter.number != number or chapter.status != "approved":
            break
        number += 1
    return number


def create(slug: str, data: VariantCreate) -> Project:
    original = projects.get_project(slug)
    guards.refuse_variant(original, "variants.no_nesting")
    projects.require_original(original, "variants.translation")
    latest = last_branch(slug)
    if data.branch_from > latest:
        raise bad_request("variants.invalid_branch", last=latest)
    with _lock:
        staging = _staging_root() / f"variant-{uuid.uuid4().hex}"
        staging.mkdir()
        try:
            now = datetime.now(UTC)
            variant = original.model_copy(
                update={
                    "slug": _free_slug(slug),
                    "title": data.title.strip() or original.title,
                    "variant_of": slug,
                    "branch_from": data.branch_from,
                    "branched_at": now,
                    "finished": False,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            _copy_files(projects.project_dir(slug), staging, data.branch_from)
            _copy_database(slug, staging, data.branch_from)
            jsonfile.write_yaml(staging / projects.PROJECT_FILE, variant.model_dump(mode="json"))
            folder = projects.projects_root() / variant.slug
            names = (p.relative_to(staging).as_posix() for p in staging.rglob("*"))
            require_short_paths(names, folder, "variants.path_too_long")
            staging.replace(folder)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    return projects.get_project(variant.slug)


def _free_slug(original: str) -> str:
    """Never the slug of a discarded variant: its costs and backups are kept under it."""
    used = {row.key for row in tracker.project_usage(original).variants}
    number = 1
    while True:
        slug = f"{original[:55]}-v{number}"
        if slug not in used and not projects.slug_used(slug):
            return slug
        number += 1


# --- Files --------------------------------------------------------------------------


def _copy_files(source: Path, target: Path, start: int) -> None:
    leftovers = shutil.ignore_patterns(*(f"*{suffix}" for suffix in SKIP_SUFFIXES))
    for name in FOLDERS:
        if (source / name).is_dir():
            shutil.copytree(
                source / name, target / name, ignore=leftovers, copy_function=jsonfile.copy
            )
    for name in FILES:
        if (source / name).is_file():
            (target / name).parent.mkdir(exist_ok=True)
            jsonfile.copy(source / name, target / name)
    notes = jsonfile.read_model(source / transfer.NOTES_FILE, StoredNotes)
    if notes is not None:
        notes.ratings = {}
        jsonfile.write_model(target / transfer.NOTES_FILE, notes)
    transfer.copy_files(source, target, range(1, start))


# --- Database -----------------------------------------------------------------------


def _copy_database(slug: str, target: Path, start: int) -> None:
    versions = [slug, *(v.slug for v in projects.variants_of(slug))]
    databases = [projects.projects_root() / name / DB_FILE for name in versions]
    _snapshot_db(databases[0], target / DB_FILE)
    with open_sqlite(target / DB_FILE, MIGRATIONS) as conn:
        shared.store_at(target, conn, start)
        reset.from_chapter(conn, start)
        ranges.assign(conn, ranges.next_range(databases))
