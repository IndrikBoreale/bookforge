"""The import of a volume that replaces nothing: BookForge may be stopped after its folder is in
place and before it is in the list of its series (#497). A book of its own would lose what it says
about the entries of the series as soon as it is added as a volume.

Meanwhile a file `placed-<slug>.<random>.running` lies in `.restore/`. At the next start the list
of volumes decides: a book that is in a series has arrived, and the import is finished. Any other
goes, and the author imports it again; its folder is kept, somebody may have worked in it."""

import contextlib
import logging
import uuid
from pathlib import Path

from app import jsonfile
from app.backup import swap
from app.backup.layout import _staging_root
from app.projects import store as projects

log = logging.getLogger(__name__)

PLACED = "placed-"
OVER = {"over": True}


def note(slug: str) -> None:
    name = f"{PLACED}{slug}.{uuid.uuid4().hex[:8]}{swap.RUNNING}"
    jsonfile.write_json(_staging_root() / name, {})


def _notes(slug: str) -> list[Path]:
    return list(_staging_root().glob(f"{PLACED}{slug}.*{swap.RUNNING}"))


def forget(slug: str) -> None:
    """The import is finished, or taken back."""
    for path in _notes(slug):
        try:
            jsonfile.retry(lambda path=path: path.unlink(missing_ok=True))
        except OSError:
            log.exception("%s goes at the next start", path)
            with contextlib.suppress(OSError):  # The author may take the book out of its series
                jsonfile.write_json(path, OVER)


def repair() -> None:
    for path in _notes("*"):
        slug = path.name.removeprefix(PLACED).split(".")[0]
        try:
            if swap.read_facts(path) != OVER:
                _repair(slug)
            forget(slug)
        except Exception:  # The others still can be; this one the next time
            log.exception("The import of %s could not be finished", slug)


def _repair(slug: str) -> None:
    from app.backup import unpack
    from app.series import store as series_store

    folder = projects.projects_root() / slug
    if not folder.exists():
        return
    if series_store.series_of_volume(slug):
        log.warning("Finishing the import of %s", slug)
        unpack.complete(slug, joins=True)
        return
    log.warning("The import of %s was not finished: import it again", slug)
    jsonfile.retry(lambda: swap._keep(folder))
