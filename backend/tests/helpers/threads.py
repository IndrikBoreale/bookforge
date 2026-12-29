"""Background threads in tests: run them inline or hold them back (`app/jobs/threads.py`)."""

from collections.abc import Callable

from app.jobs import threads

# Seconds a test waits for something that must happen. It costs time only when the test fails, and a
# loaded computer needs some of it: a short limit fails there without a real fault (#573, #518).
# To show that something does not wait for another thing, hold that back for longer (`HOLD`).
PATIENCE = 30
HOLD = 2 * PATIENCE


def run_inline(monkeypatch) -> None:
    monkeypatch.setattr(threads, "spawn", lambda target, name="": target())


def hold(monkeypatch) -> list[Callable[[], None]]:
    """Started work is collected instead of run; call an item to run it."""
    pending: list[Callable[[], None]] = []
    monkeypatch.setattr(threads, "spawn", lambda target, name="": pending.append(target))
    return pending
