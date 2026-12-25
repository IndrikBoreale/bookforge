"""Files that are locked or cannot be written completely, the same on every system.

Only Windows refuses to open a file while it is replaced, and to move it while it is open. The
fakes here raise what Windows raises, so these tests mean the same on Linux, where CI runs."""

import errno
import io
import shutil
from pathlib import Path
from types import SimpleNamespace

from app import jsonfile


def record_pauses(monkeypatch) -> list[float]:
    """The pauses of `jsonfile.retry`, recorded instead of waited for."""
    pauses: list[float] = []
    monkeypatch.setattr(jsonfile, "time", SimpleNamespace(sleep=pauses.append))
    return pauses


def lock_reads(monkeypatch, name: str, times: float) -> list[float]:
    """The first `times` reads of files called `name` fail like on Windows while the file is
    replaced. Returns the pauses of the retries."""
    failures = 0

    def locked(real):
        def read(path, *args, **kwargs):
            nonlocal failures
            if path.name == name and failures < times:
                failures += 1
                raise PermissionError("locked")
            return real(path, *args, **kwargs)

        return read

    for method in ("read_text", "read_bytes"):
        monkeypatch.setattr(Path, method, locked(getattr(Path, method)))
    return record_pauses(monkeypatch)


def refuse_copies(monkeypatch, name: str, error: OSError | None = None) -> list[float]:
    """Files called `name` cannot be copied: like on Windows while another program has them open,
    where the error names no file, or with `error`. Returns the pauses of the retries."""
    real = shutil.copy2

    def copy(source, target, **kwargs):
        if Path(source).name == name:
            raise error or PermissionError(errno.EACCES, "used by another process")
        return real(source, target, **kwargs)

    monkeypatch.setattr(shutil, "copy2", copy)
    return record_pauses(monkeypatch)


def break_off_writes(monkeypatch, marker: str) -> None:
    """A write of a text or bytes containing `marker` stops halfway, as on a full disk. Patched
    below Path.write_text, Path.write_bytes and os.fdopen, which all open through io.open."""
    real = io.open

    def opener(*args, **kwargs):
        file = real(*args, **kwargs)
        write = file.write

        def interrupted(data):
            found = marker if isinstance(data, str) else marker.encode()
            if found in (data if isinstance(data, str) else bytes(data)):
                write(data[: len(data) // 2])
                raise OSError(errno.ENOSPC, "disk full")
            return write(data)

        file.write = interrupted
        return file

    monkeypatch.setattr(io, "open", opener)


def on_read(monkeypatch, name: str, before=None, after=None) -> None:
    """Calls `before()` and `after()` around the first read (open or copy) of a file called
    `name`: something else happens to it at that moment."""
    reads = 0

    def watched(real):
        def read(path, *args, **kwargs):
            nonlocal reads
            if Path(path).name != name:
                return real(path, *args, **kwargs)
            reads += 1
            first = reads == 1
            if first and before:
                before()
            result = real(path, *args, **kwargs)
            if first and after:
                if hasattr(result, "read"):  # an open file: read it first, as the caller would
                    content = result.read()
                    result.close()
                    result = io.BytesIO(content)
                after()
            return result

        return read

    monkeypatch.setattr(Path, "open", watched(Path.open))
    monkeypatch.setattr(shutil, "copy2", watched(shutil.copy2))


ALWAYS = range(1, 1000)


def lasting(move: int) -> range:
    """The numbers of a move that fails until `jsonfile.retry` gives up."""
    return range(move, move + jsonfile.REPLACE_ATTEMPTS)


class Moves:
    """Folder moves fail as on Windows while a file in the folder is open: `failing` says which
    ones, counted from 1. `before` is called ahead of a move with its number."""

    def __init__(self, monkeypatch, failing=(), before=None, error=errno.EACCES) -> None:
        self.count = 0
        real = Path.replace

        def replace(path, target):
            if not path.is_dir():
                return real(path, target)
            self.count += 1
            if before:
                before(self.count)
            if self.count in failing:
                raise OSError(error, "in use")  # EACCES makes it a PermissionError
            return real(path, target)

        monkeypatch.setattr(Path, "replace", replace)
        record_pauses(monkeypatch)
