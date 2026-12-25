"""One BookForge per data folder holds a lock, so that a second start does not repair what the
first one is working on (`recover` in `backup/swap.py`).

The lock is one of the system on an open file: it ends with the process, also after a crash or a
power loss. The file itself stays and means nothing."""

import logging
import os
import threading
from pathlib import Path
from typing import IO

from app import jsonfile
from app.config import get_settings

log = logging.getLogger(__name__)

LOCK_FILE = "running.lock"
# Windows refuses to read a locked part of a file. Far behind its end, so that the data folder can
# still be copied while BookForge runs.
POSITION = 1 << 30
_held: dict[Path, IO[bytes]] = {}
_guard = threading.Lock()


def _lock(file: IO[bytes]) -> None:
    """A PermissionError if another process has the lock."""
    if os.name == "nt":
        import msvcrt

        os.lseek(file.fileno(), POSITION, os.SEEK_SET)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        return
    import fcntl

    try:
        fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        raise PermissionError(exc.errno, exc.strerror) from exc


def hold(*, wait: bool = False) -> bool:
    """Whether the data folder is this process's, from now on until it ends. `wait` gives one that
    is just ending a second. Where there are no locks (some network drives) it counts as ours:
    not repairing at all would be worse than the rare second start."""
    path = get_settings().bookforge_data.absolute() / LOCK_FILE
    with _guard:
        if path in _held:
            return True
        file = None
        try:
            file = path.open("ab")
            jsonfile.retry(lambda: _lock(file)) if wait else _lock(file)
        except OSError as exc:
            if file:
                file.close()
                if isinstance(exc, PermissionError):
                    return False
            log.warning("No lock on %s", path, exc_info=True)
            return True
        _held[path] = file
        return True


def release() -> None:
    """For tests, whose data folders are thrown away; otherwise the end of the process does it."""
    with _guard:
        while _held:
            _held.popitem()[1].close()
