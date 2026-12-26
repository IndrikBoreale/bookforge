"""Whether a folder is there, without waiting long for a drive that does not answer."""

import logging
import threading
from pathlib import Path

from app.jobs import threads

log = logging.getLogger(__name__)

# A sleeping external drive needs some seconds to answer. For a network drive that is gone Windows
# can take a minute, and the page would wait with it.
WAIT_SECONDS = 8.0
# For a backup, which no page waits for. Not without end: later imports wait for this one.
PATIENT_SECONDS = 180.0


class _Look:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.found = False


_looks: dict[Path, _Look] = {}
_lock = threading.Lock()


def is_folder(path: Path, *, patient: bool = False) -> bool:
    """False also if there is no answer in time, for which `patient` waits longer. The look then
    goes on in its thread, and the next question waits for the same one."""
    with _lock:
        look = _looks.get(path)
        started = look is None
        if look is None:
            look = _looks[path] = _Look()
    if started:
        threads.spawn(lambda: _run(path, look), name="backup-folder")
    return look.done.wait(PATIENT_SECONDS if patient else WAIT_SECONDS) and look.found


def _run(path: Path, look: _Look) -> None:
    try:
        look.found = path.is_dir()
    except OSError:
        log.warning("%s cannot be reached", path, exc_info=True)
    finally:
        with _lock:
            _looks.pop(path, None)
        look.done.set()
