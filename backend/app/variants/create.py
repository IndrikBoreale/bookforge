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
from app.backup import auto
from app.backup.layout import DB_FILE, _staging_root
from app.backup.pack import _snapshot_db
from app.chapters import store as chapters
from app.content_notes.models import StoredNotes
from app.costs import tracker
from app.db import open_sqlite
from app.errors import bad_request
from app.projects import store as projects
from app.projects.db import MIGRATIONS
from app.projects.models import Project
from app.variants import guards, ranges, reset, shared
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
NOTES_FILE = "content_notes.json"
# Per-chapter files copied for the chapters before the branch; the number is in the name
CHAPTER_FILES = (("chapters", "*.md"), ("craft", "chapter-*.json"))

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
            staging.replace(projects.projects_root() / variant.slug)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    return projects.get_project(variant.slug)


def _free_slug(original: str) -> str:
    """Never the slug of a discarded variant: its costs and backups are kept under it."""
    used = {row.key for row in tracker.project_usage(original).variants}
    number = 1
    while True:
        slug = f"{original[:55]}-v{number}"
        taken = (projects.projects_root() / slug).exists() or (auto.backup_root() / slug).exists()
        if slug not in used and not taken:
            return slug
        number += 1


# --- Files --------------------------------------------------------------------------


def _copy_files(source: Path, target: Path, start: int) -> None:
    for name in FOLDERS:
        if (source / name).is_dir():
            shutil.copytree(source / name, target / name)
    for name in FILES:
        if (source / name).is_file():
            (target / name).parent.mkdir(exist_ok=True)
            shutil.copy2(source / name, target / name)
    for folder, pattern in CHAPTER_FILES:
        for path in (source / folder).glob(pattern):
            if _chapter_of(path) < start:
                (target / folder).mkdir(exist_ok=True)
                shutil.copy2(path, target / folder / path.name)
    notes = jsonfile.read_model(source / NOTES_FILE, StoredNotes)
    if notes is not None:
        notes.ratings = {n: r for n, r in notes.ratings.items() if n < start}
        jsonfile.write_model(target / NOTES_FILE, notes)


def _chapter_of(path: Path) -> int:
    """`03-title.md` and `chapter-3.json` -> 3"""
    return int(path.stem.removeprefix("chapter-").split("-")[0])


# --- Database -----------------------------------------------------------------------


def _copy_database(slug: str, target: Path, start: int) -> None:
    versions = [slug, *(v.slug for v in projects.variants_of(slug))]
    databases = [projects.projects_root() / name / DB_FILE for name in versions]
    _snapshot_db(databases[0], target / DB_FILE)
    with open_sqlite(target / DB_FILE, MIGRATIONS) as conn:
        shared.store_at(target, conn, start)
        reset.from_chapter(conn, start)
        ranges.assign(conn, ranges.next_range(databases))
