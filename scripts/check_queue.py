"""One heavy check at a time on this computer. scripts/check.py takes a turn for every test run
and build, so several worktrees do not slow each other down or fight over the ports of the
end-to-end tests. Standard library only.

The turn is a lock on a file in the Git folder all worktrees share. The operating system frees
it when its process ends, also after a crash, so a leftover file never blocks anyone.
"""

import contextlib
import os
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

LOCK = "bookforge-check.lock"
HOLDER = "bookforge-check.txt"  # who has the turn; a file of its own, Windows blocks the locked one
POLL_SECONDS = 1.0
REMIND_SECONDS = 120.0

if sys.platform == "win32":
    import msvcrt

    def _try_lock(file: BinaryIO) -> bool:
        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def _unlock(file: BinaryIO) -> None:
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _try_lock(file: BinaryIO) -> bool:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def _unlock(file: BinaryIO) -> None:
        fcntl.flock(file, fcntl.LOCK_UN)


def _holder(folder: Path) -> str:
    try:
        return (folder / HOLDER).read_text("utf-8").strip() or "another check"
    except (OSError, UnicodeDecodeError):
        return "another check"


@contextlib.contextmanager
def turn(folder: Path, who: str) -> Iterator[float]:
    """Waits until no other check on this computer runs a heavy step; yields the seconds waited."""
    began = time.monotonic()
    reminded = None
    with open(folder / LOCK, "ab+") as file:
        while not _try_lock(file):
            now = time.monotonic()
            if reminded is None or now - reminded >= REMIND_SECONDS:
                reminded = now
                print(f"{who}: waiting for {_holder(folder)} ({now - began:.0f} s)", flush=True)
            time.sleep(POLL_SECONDS)
        waited = time.monotonic() - began
        try:
            with contextlib.suppress(OSError):  # only a hint for the others
                (folder / HOLDER).write_text(f"{who}, process {os.getpid()}", "utf-8")
            yield waited
        finally:
            _unlock(file)
