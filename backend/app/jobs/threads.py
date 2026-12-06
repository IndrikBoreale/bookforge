"""The one place background threads start (server jobs, the autopilot, the beta report).

Call it as `threads.spawn(work, name="...")`; tests replace `threads.spawn` once to run the
work synchronously or to hold it back (`tests/helpers/threads.py`)."""

import threading
from collections.abc import Callable


def spawn(target: Callable[[], None], name: str = "background") -> None:
    threading.Thread(target=target, daemon=True, name=name).start()
