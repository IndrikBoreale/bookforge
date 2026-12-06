"""Background threads in tests: run them inline or hold them back (`app/jobs/threads.py`)."""

from collections.abc import Callable

from app.jobs import threads


def run_inline(monkeypatch) -> None:
    monkeypatch.setattr(threads, "spawn", lambda target, name="": target())


def hold(monkeypatch) -> list[Callable[[], None]]:
    """Started work is collected instead of run; call an item to run it."""
    pending: list[Callable[[], None]] = []
    monkeypatch.setattr(threads, "spawn", lambda target, name="": pending.append(target))
    return pending
