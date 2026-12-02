"""Autopilot run per chapter (M19): draft, evaluate, fix passages, repeat until the quality
gates pass, the rounds or the cost limit run out, or the rounds stop making progress.

The run happens in a background thread so closing the browser does not stop it; the UI
polls the status. The log of the last run is kept in autopilot/chapter-<n>.json. The
autopilot never approves a chapter: the author still decides.

The run state and log live in `state.py`, the cost estimate in `estimate.py`, the step
loop in `loop.py`; this module stays the entry point and re-exports their names.
"""

import threading
from collections.abc import Callable
from datetime import UTC, datetime

from app.autopilot import settings as autopilot_settings
from app.autopilot.estimate import (
    PASSAGE_CONTEXT_WORDS,
    PASSAGE_WORDS,
    REVIEW_OUTPUT,
    VERIFY_OUTPUT,
    _models,
    _unit_costs,
    estimate,
)
from app.autopilot.loop import (
    ACTION,
    _execute,
    _mark_checked,
    _Runner,
    _Stop,
)
from app.autopilot.models import AutopilotRun
from app.autopilot.state import (
    _cancelled,
    _latest_version,
    _lock,
    _path,
    _require_startable,
    _running,
    _save,
    load_run,
)
from app.costs import tracker
from app.generation import pipeline

__all__ = [
    "ACTION",
    "PASSAGE_CONTEXT_WORDS",
    "PASSAGE_WORDS",
    "REVIEW_OUTPUT",
    "VERIFY_OUTPUT",
    "_Runner",
    "_Stop",
    "_cancelled",
    "_execute",
    "_latest_version",
    "_lock",
    "_mark_checked",
    "_models",
    "_path",
    "_require_startable",
    "_running",
    "_save",
    "_unit_costs",
    "cancel",
    "estimate",
    "load_run",
    "spawn",
    "start",
]


def _thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="autopilot").start()


# Replaceable in tests to run synchronously
spawn: Callable[[Callable[[], None]], None] = _thread


# --- Start, cancel ------------------------------------------------------------------------


def start(slug: str, number: int) -> AutopilotRun:
    _require_startable(slug, number)
    # The autopilot never confirms an exhausted budget on the author's behalf
    tracker.check_budget(tracker.UsageContext(project=slug, chapter=number))
    cfg = autopilot_settings.get(slug)
    guard = pipeline._Guard(slug, number)
    guard.__enter__()  # chapter.busy if a draft or passage rewrite is running
    run = AutopilotRun(
        chapter=number,
        status="running",
        step="check",
        start_version=_latest_version(slug, number),
        max_cost_usd=cfg.max_cost_usd,
        max_iterations=cfg.max_iterations,
        started_at=datetime.now(UTC),
    )
    with _lock:
        _running.add((slug, number))
        _cancelled.discard((slug, number))
    try:
        _save(slug, run)
    except Exception:
        with _lock:
            _running.discard((slug, number))
        guard.__exit__()
        raise
    spawn(lambda: _execute(slug, number, cfg, run, guard))
    return run


def cancel(slug: str, number: int) -> AutopilotRun | None:
    with _lock:
        if (slug, number) in _running:
            _cancelled.add((slug, number))
    return load_run(slug, number)
