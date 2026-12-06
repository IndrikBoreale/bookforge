"""Atomic files: written to `<name>.tmp` and moved into place, so a crash never leaves a
half-written file. Missing files read as a default."""

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

log = logging.getLogger(__name__)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, "utf-8")
    tmp.replace(path)


def write_model(path: Path, model: BaseModel) -> None:
    write_text(path, model.model_dump_json(indent=2))


def write_json(path: Path, data: Any) -> None:
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False))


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
        return model.model_validate_json(path.read_text("utf-8"))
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
