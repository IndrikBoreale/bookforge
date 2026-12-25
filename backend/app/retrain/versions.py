"""Adapter versions of a style model per language and genre (M22).

Layout of `data/models/style-<lang>-<genre>/` (read by `finetune/serve.py` via
`finetune/bookforge_ft/versions.py`):
- `versions/<id>/` with the adapter and `bookforge.json`, one folder per training run;
- `current.json`, the active pointer `{"version", "previous", "activated_at"}`, written atomically;
- a hand-trained adapter directly in the folder is adopted as version `manual` without moving it.
"""

import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

from app import jsonfile
from app.config import get_settings
from app.errors import conflict, not_found
from app.retrain.models import StyleModelVersion, StyleModelVersions

POINTER = "current.json"
MANUAL = "manual"
KEEP = 3
# Missing or no complete file. Any other error is raised: taken for missing, a locked pointer
# would let `prune` delete the version in use.
_MISSING = (FileNotFoundError, NotADirectoryError, ValueError)
_VERSION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def model_dir(language: str, genre: str) -> Path:
    return get_settings().bookforge_data / "models" / f"style-{language}-{genre}"


def _version_path(folder: Path, version: str) -> Path | None:
    if version == MANUAL:
        return folder
    if not _VERSION_ID.match(version) or version.endswith(".tmp"):
        return None
    return folder / "versions" / version


def _info(path: Path | None) -> dict | None:
    """`bookforge.json` of a version folder, or None if it is no complete adapter."""
    if path is None:
        return None
    try:
        return json.loads(jsonfile.read_text(path / "bookforge.json"))
    except _MISSING:
        return None


def _version_ids(folder: Path) -> list[str]:
    """Trained versions under `versions/`, newest first (ids are timestamps)."""
    root = folder / "versions"
    if not root.is_dir():
        return []
    ids = [p.name for p in root.iterdir() if p.is_dir() and _info(_version_path(folder, p.name))]
    return sorted(ids, reverse=True)


def _pointer(folder: Path) -> dict:
    try:
        return json.loads(jsonfile.read_text(folder / POINTER))
    except _MISSING:
        return {}


def _exists(folder: Path, version: str | None) -> bool:
    return bool(version) and _info(_version_path(folder, version)) is not None


def _active(folder: Path) -> str | None:
    """The version the server loads: the pointer's, or `manual` for a folder without pointer."""
    version = _pointer(folder).get("version")
    if version is not None:
        return version if _exists(folder, version) else None
    return MANUAL if _exists(folder, MANUAL) else None


def _write_pointer(folder: Path, version: str, previous: str | None) -> None:
    data = {
        "version": version,
        "previous": previous,
        "activated_at": datetime.now(UTC).isoformat(),
    }
    jsonfile.write_json(folder / POINTER, data)


def list_versions(language: str, genre: str) -> StyleModelVersions:
    folder = model_dir(language, genre)
    active = _active(folder)
    previous = _pointer(folder).get("previous")
    ids = _version_ids(folder) + ([MANUAL] if _exists(folder, MANUAL) else [])
    versions = []
    for version in ids:
        info = _info(_version_path(folder, version)) or {}
        versions.append(
            StyleModelVersion(
                id=version,
                manual=version == MANUAL,
                active=version == active,
                trained_at=info.get("trained_at"),
                train_examples=info.get("train_examples"),
                base_model=info.get("base_model"),
            )
        )
    return StyleModelVersions(
        active=active,
        previous=previous if _exists(folder, previous) else None,
        versions=versions,
    )


def activate(language: str, genre: str, version: str) -> StyleModelVersions:
    folder = model_dir(language, genre)
    if not _exists(folder, version):
        raise not_found("retrain.version_not_found", version=version)
    active = _active(folder)
    if version != active:
        _write_pointer(folder, version, active)
    return list_versions(language, genre)


def rollback(language: str, genre: str) -> StyleModelVersions:
    """Activates the previously active version (a second rollback switches back)."""
    folder = model_dir(language, genre)
    previous = _pointer(folder).get("previous")
    if not _exists(folder, previous):
        raise conflict("retrain.no_previous")
    return activate(language, genre, previous)


def prune(language: str, genre: str, keep: int = KEEP) -> list[str]:
    """Deletes all but the newest `keep` trained versions; never the active one or `manual`."""
    folder = model_dir(language, genre)
    active = _active(folder)
    removed = [v for v in _version_ids(folder)[keep:] if v != active]
    for version in removed:
        shutil.rmtree(folder / "versions" / version)
    return removed


def version_dir(language: str, genre: str, version: str) -> Path | None:
    """Folder of a version (`manual` is the model folder itself), None for an invalid id."""
    return _version_path(model_dir(language, genre), version)
