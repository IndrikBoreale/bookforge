"""BookForge backend. The version has one source, backend/pyproject.toml (docs/releasing.md),
so a release changes no Python file. uv does not install the app as a package (no build
system), so the file is read directly; installed package metadata is only the fallback."""

import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def _read_version() -> str:
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    if pyproject.is_file():
        return tomllib.loads(pyproject.read_text("utf-8"))["project"]["version"]
    try:
        return version("bookforge-backend")
    except PackageNotFoundError:
        return "0.0.0"


__version__ = _read_version()
