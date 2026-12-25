"""Atomic files: written to a temporary `<name>.<random>.tmp` and moved into place, so a crash
never leaves a half-written file and concurrent writers never share a temporary file.
Missing files read as a default."""

import json
import logging
import os
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

import yaml
from pydantic import BaseModel

log = logging.getLogger(__name__)

# The C parser is many times faster; a PyYAML build without libyaml lacks it.
YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

# Total wait of the retries: about 1.2 s
REPLACE_ATTEMPTS = 15


def retry[T](action: Callable[[], T]) -> T:
    """On Windows a file cannot be opened while it is being replaced, nor replaced while
    another thread has it open; such locks last milliseconds, so retry briefly."""
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            return action()
        except PermissionError:
            if attempt == REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(0.01 * (attempt + 1))
    raise AssertionError("unreachable")


def read_text(path: Path) -> str:
    """The file's text; tolerates a concurrent write_text of the same file."""
    return retry(lambda: path.read_text("utf-8"))


def read_bytes(path: Path) -> bytes:
    return retry(path.read_bytes)


def copy(source: Path, target: Path) -> None:
    """Copies a file that may be replaced at the same moment, with its times. `target` is
    written directly: use it for a folder nobody reads yet."""
    retry(lambda: shutil.copy2(source, target))


def write_text(path: Path, text: str, *, newline: str | None = None) -> None:
    """`newline` as in `open`: the platform's line ends, or always the given one."""
    _write(path, lambda fd: os.fdopen(fd, "w", encoding="utf-8", newline=newline), text)


def write_bytes(path: Path, content: bytes) -> None:
    _write(path, lambda fd: os.fdopen(fd, "wb"), content)


def _write[T: (str, bytes)](path: Path, open_file: Callable[[int], IO[T]], content: T) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # A temporary file of its own per write: concurrent writers of the same file never share
    # one. The ".tmp" suffix keeps it out of backups (backup/layout.py).
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.", suffix=".tmp")
    tmp = Path(name)
    try:
        with open_file(fd) as file:
            file.write(content)
        retry(lambda: tmp.replace(path))
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def write_model(path: Path, model: BaseModel) -> None:
    write_text(path, model.model_dump_json(indent=2))


def write_json(path: Path, data: Any) -> None:
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False))


def load_yaml(text: str) -> Any:
    """Like `yaml.safe_load`, with the C parser where PyYAML has it."""
    return yaml.load(text, Loader=YAML_LOADER)


def write_yaml(path: Path, data: Any) -> None:
    write_text(path, yaml.safe_dump(data, allow_unicode=True, sort_keys=False))


def read_model[M: BaseModel, D](
    path: Path, model: type[M], default: D = None, *, lenient: bool = True
) -> M | D:
    """The file as `model`, or `default` if it is missing. An unreadable file is logged and
    read as `default` too, unless `lenient=False`: then the validation error is raised."""
    if not path.is_file():
        return default
    try:
        return model.model_validate_json(read_text(path))
    except ValueError:
        if not lenient:
            raise
        log.warning("Ignoring unreadable %s", path)
        return default


class JsonDoc[M: BaseModel]:
    """One JSON file per key (e.g. per project) holding a model: replaces the hand-written
    `_path/_load/_save` triplets.

        reviews = JsonDoc(lambda slug: projects.project_dir(slug) / "review.json",
                          StoredReview, StoredReview)
        stored = reviews.load(slug); ...; reviews.save(slug, stored)

    `default` is a value or a factory (called for every missing file, so a mutable default
    is never shared). `lenient=False` raises on an unreadable file instead of using the
    default."""

    def __init__(
        self, path_fn: Callable[..., Path], model: type[M], default: Any = None, *, lenient=True
    ) -> None:
        self.path, self.model, self.default, self.lenient = path_fn, model, default, lenient

    def load(self, *key: Any) -> M:
        default = self.default() if callable(self.default) else self.default
        return read_model(self.path(*key), self.model, default, lenient=self.lenient)

    def save(self, *args: Any) -> None:
        """`save(*key, model)`."""
        *key, model = args
        write_model(self.path(*key), model)
