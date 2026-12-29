"""Discards a plot variant (M31): a backup first, then its folder goes. The original, the
series, the costs and the backups stay."""

import logging
import shutil
import uuid

from app import jsonfile
from app.backup import auto
from app.backup.layout import _staging_root
from app.errors import bad_request, conflict
from app.jobs.queue import service as queue
from app.projects import store as projects
from app.projects.models import Project
from app.variants.idle import LOCK, require_idle
from app.variants.models import DiscardedVariant

log = logging.getLogger(__name__)


def require_backup_outside(slug: str) -> None:
    """A backup folder inside the project would go with it."""
    folder = projects.project_dir(slug)
    if auto.backup_root().resolve().is_relative_to(folder.resolve()):
        raise bad_request("backup.folder_invalid", folder=str(auto.backup_root()))


def discard(slug: str) -> DiscardedVariant:
    with LOCK:
        variant = projects.get_project(slug)
        # The one guard between this and a real book
        if not variant.variant_of:
            raise bad_request("variants.no_variant")
        require_idle(slug)
        require_backup_outside(slug)
        info = auto.create_backup(slug, "pre-discard", prune=False)
        backup = auto.backup_path(slug, info.name)
        delete(variant)
    return DiscardedVariant(title=variant.title, original=variant.variant_of, backup=str(backup))


def delete(variant: Project) -> None:
    """Deletes the folder of a variant that is backed up. Moved away in one step: a file still
    open keeps the variant as a whole."""
    if not variant.variant_of:
        raise bad_request("variants.no_variant")
    folder = projects.project_dir(variant.slug)
    trash = _staging_root() / f"discarded-{uuid.uuid4().hex}"
    try:
        jsonfile.retry(lambda: folder.replace(trash))
    except OSError:
        log.warning("Could not move the variant %s away", variant.slug, exc_info=True)
        raise conflict("variants.in_use", title=variant.title) from None
    queue.forget(variant.slug)
    shutil.rmtree(trash, ignore_errors=True)
