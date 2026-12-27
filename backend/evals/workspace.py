"""The throwaway data folder every command works in.

The environment is changed before the app reads its settings, so no app code ever sees the
real data folder. A dry run also gets a dummy API key: it could not call Claude if it tried.
This module imports nothing of the app at the top, on purpose.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

DUMMY_KEY = "evals-dry-run-no-key"


class UnsafeDataFolder(RuntimeError):
    """The app would have worked on real data."""


class NoKey(RuntimeError):
    """A paid run without an API key."""


@dataclass(frozen=True)
class Workspace:
    data: Path  # the throwaway folder
    results: Path  # real data folder: evals/results
    own_cases: Path  # real data folder: evals/cases, read only


def check_folder(resolved: Path, throwaway: Path, real: list[Path]) -> None:
    """Refuses unless the app works in `throwaway`, away from every real data folder."""
    resolved, throwaway = resolved.resolve(), throwaway.resolve()
    if resolved != throwaway:
        raise UnsafeDataFolder(f"The app uses {resolved}, not the temporary folder.")
    for folder in (r.resolve() for r in real):
        if resolved == folder or folder in resolved.parents or resolved in folder.parents:
            raise UnsafeDataFolder(f"The temporary folder overlaps the data folder {folder}.")


def _environment(data: Path, paid: bool, models: dict[str, str]) -> dict[str, str]:
    env = {
        "BOOKFORGE_DATA": str(data),
        "BOOKFORGE_FAKE_LLM": "false",
        "BOOKFORGE_SYNC_REPO": "",
        **models,
    }
    if not paid:
        env["ANTHROPIC_API_KEY"] = DUMMY_KEY
    return env


@contextmanager
def open_workspace(paid: bool = False) -> Iterator[Workspace]:
    """`paid`: keep the API key of the normal settings, for a run with --confirm."""
    from app.config import REPO_ROOT, Settings, get_settings

    # A look at the configured values only: this instance is never handed to the app
    configured = Settings()
    if paid and (configured.bookforge_fake_llm or not configured.api_key_configured):
        raise NoKey("A paid run needs ANTHROPIC_API_KEY in .env and BOOKFORGE_FAKE_LLM off.")
    real = [REPO_ROOT / "data", configured.bookforge_data]
    # "Today" is what the app ships, not what this computer's .env chose
    models = {
        name.upper(): str(field.default)
        for name, field in Settings.model_fields.items()
        if name.startswith("bookforge_model_")
    }
    with TemporaryDirectory(prefix="bookforge-evals-", ignore_cleanup_errors=True) as folder:
        env = _environment(Path(folder), paid, models)
        before = {name: os.environ.get(name) for name in env}
        os.environ.update(env)
        get_settings.cache_clear()
        try:
            check_folder(get_settings().bookforge_data, Path(folder), real)
            # Loads every feature, so the approval call has all its parts as in the app
            import app.main  # noqa: F401

            evals = configured.bookforge_data / "evals"
            yield Workspace(Path(folder), evals / "results", evals / "cases")
        finally:
            for name, value in before.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
            get_settings.cache_clear()
