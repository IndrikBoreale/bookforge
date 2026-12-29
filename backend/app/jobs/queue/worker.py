"""Works through the queue: one thread that lives only while there is something to do.

After a restart nothing starts by itself, that would spend money unasked: what was running is
interrupted and what waits is held until the author goes on (`resume`). The queue is held as well
when an error would hit every task (no valid key, no credits, no connection)."""

import logging
import threading
import time

from app.costs.tracker import UsageContext, usage_context
from app.errors import AppError
from app.jobs import threads
from app.jobs.queue import store, tasks
from app.jobs.queue.models import QueuedTask
from app.projects import store as projects

log = logging.getLogger(__name__)

THREAD = "queue"
RESTART = "restart"
# These hit every other task as well
HOLDING = {
    "llm.no_api_key",
    "llm.auth_failed",
    "llm.permission_denied",
    "llm.credits_exhausted",
    "llm.connection_error",
}
# Something else does the same or holds what the task needs: it tries again later
BUSY = {"script.analysis_busy", "timeline.script_busy"}
RETRY_SECONDS = 5.0

_state = threading.Condition()
_alive = False
_ready = False  # Whether what an earlier start of BookForge left has been looked at
_held: str | None = None
_retry_at: dict[int, float] = {}


def reset() -> None:
    """As after a start of BookForge (tests)."""
    global _alive, _ready, _held
    with _state:
        _alive, _ready, _held = False, False, None
        _retry_at.clear()


def prepare() -> None:
    """Before the queue is used for the first time since the start."""
    global _ready, _held
    with _state:
        if _ready:
            return
        store.interrupt_running()
        if store.waiting():
            _held = RESTART
        _ready = True


def held() -> str | None:
    """Why the queue does not go on: `restart` or an error code. None as long as nothing waits."""
    global _held
    with _state:
        if _held and not store.waiting():
            _held = None
        return _held


def resume() -> None:
    global _held
    with _state:
        _held = None
    kick()


def kick() -> None:
    """Something may be able to start."""
    global _alive
    with _state:
        if _held:
            return
        if _alive:
            _state.notify_all()
            return
        _alive = True
    try:
        threads.spawn(_work, name=THREAD)
    except BaseException:
        with _state:
            _alive = False
        raise


def _work() -> None:
    global _alive
    while True:
        try:
            item = _next()
            if item is not None:
                _run(item)
                continue
            with _state:
                # `kick` needs the same lock: what was added until now is seen here
                if _held or not store.waiting():
                    _alive = False
                    return
        except Exception:  # The database is locked or the disk is full: try again
            log.exception("The queue could not go on")
        with _state:
            _state.wait(RETRY_SECONDS)


def _gone(slug: str) -> bool:
    """A book that only cannot be read is not gone: its task fails and says why."""
    try:
        return projects.stored(slug) is None
    except projects.UNREADABLE:
        return False


def _next() -> QueuedTask | None:
    """Claims the first item that can start."""
    if _held:
        return None
    now = time.monotonic()
    for item in store.waiting():
        if _gone(item.project):
            store.discard([item.id])
        elif _retry_at.get(item.id, 0) <= now and store.claim(item.id):
            _retry_at.pop(item.id, None)
            return item
    return None


def _run(item: QueuedTask) -> None:
    global _held
    # The thread has an empty context: costs go where the author's request would have booked them
    ctx = UsageContext(item.project, item.chapter, item.action, item.budget_confirmed)
    try:
        with usage_context(ctx):
            result = tasks.get(item.kind).run(item)
        store.finish(item.id, "done", result=result)
    except AppError as exc:
        code = exc.detail["code"]
        if code in BUSY:
            _retry_at[item.id] = time.monotonic() + RETRY_SECONDS
            store.wait_again(item.id)
            return
        store.finish(item.id, "failed", error=exc.detail)
        if code in HOLDING:
            with _state:
                _held = code
    except Exception:
        log.exception("Queued job %s of %s failed", item.kind, item.project)
        store.finish(item.id, "failed", error={"code": "unknown", "params": {}})
