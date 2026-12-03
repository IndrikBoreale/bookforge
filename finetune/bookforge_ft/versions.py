"""Adapter versions of a style model folder (M22), without GPU dependencies.

Layout of `data/models/style-<lang>-<genre>/`:
- `versions/<id>/`: one trained adapter per version, each with `bookforge.json`;
- `current.json`: the active pointer, `{"version": "<id>", "previous": ..., "activated_at": ...}`;
- a hand-trained adapter directly in the folder is version `manual`.

A folder without `current.json` loads as before (the adapter in the folder itself).
The BookForge backend writes the pointer (`backend/app/retrain/versions.py`).
"""

import json
import re
from pathlib import Path

POINTER = "current.json"
MANUAL = "manual"
_VERSION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


def version_path(model_dir: Path, version: str) -> Path:
    """Folder of a version; `manual` is the model folder itself."""
    if version == MANUAL:
        return model_dir
    if not _VERSION_ID.match(version) or version.endswith(".tmp"):
        raise ValueError(f"Invalid adapter version '{version}' in {model_dir / POINTER}")
    return model_dir / "versions" / version


def resolve_adapter(model_dir: Path) -> tuple[Path, str | None]:
    """Adapter folder to load and its version id (None for a folder without pointer)."""
    pointer = model_dir / POINTER
    if not pointer.exists():
        return model_dir, None
    version = str(json.loads(pointer.read_text("utf-8")).get("version") or "")
    folder = version_path(model_dir, version)
    if not (folder / "bookforge.json").exists():
        raise FileNotFoundError(f"Adapter version '{version}' has no bookforge.json in {folder}")
    return folder, version


def is_local_client(host: str | None) -> bool:
    """Admin endpoints accept only clients on this machine (WSL forwards Windows as 127.0.0.1)."""
    if not host:
        return False
    return host in LOCAL_HOSTS or host.startswith("127.") or host == "::ffff:127.0.0.1"
