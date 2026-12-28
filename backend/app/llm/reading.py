"""Reads a streamed answer in a thread of its own, so that it can be cancelled while Claude is
silent (#448).

A generator that waits for Claude cannot be closed from outside. `read_in_thread` therefore hands
out an empty piece (`WAITING`) whenever nothing came for `HEARTBEAT` seconds: whoever reads it gets
control back regularly and cancels by closing the generator, from the thread that reads it. That
ends the connection (`Cancel`) and books the usage so far.
"""

import queue
import threading
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from contextvars import Context, ContextVar
from typing import Any

WAITING = ""
HEARTBEAT = 0.1
# How long a cancel waits until the usage is booked. Only a call that Claude has not even begun to
# answer, or a fake that sleeps, takes longer; its thread then books on its own.
CLOSE_WAIT = 0.5


class Cancel:
    """Tells a running call that nobody waits for its answer any more."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._set = threading.Event()
        self._hang_up: Callable[[], None] | None = None

    def set(self) -> None:
        with self._lock:
            self._set.set()
            hang_up = self._hang_up
        if hang_up is not None:
            hang_up()

    def is_set(self) -> bool:
        return self._set.is_set()

    def wait(self, seconds: float) -> bool:
        """A pause that a cancel ends early; True if it did."""
        return self._set.wait(seconds)

    @contextmanager
    def ends_with(self, hang_up: Callable[[], None]) -> Iterator[None]:
        """Within the block a cancel calls `hang_up`, from another thread; at once if it came
        before the block."""
        with self._lock:
            self._hang_up = hang_up
        try:
            if self.is_set():
                hang_up()
            yield
        finally:
            with self._lock:
                self._hang_up = None


_cancel: ContextVar[Cancel | None] = ContextVar("bookforge_cancel", default=None)


def current_cancel() -> Cancel:
    """The cancel of the stream this thread reads (one that never comes outside of a stream)."""
    return _cancel.get() or Cancel()


_begun: ContextVar[Callable[[], None] | None] = ContextVar("bookforge_begun", default=None)


def answer_begun() -> None:
    """Called by a stream when Claude begins to answer, long before the first text while it thinks.
    From then on other calls can read what this one wrote to the prompt cache."""
    if (begun := _begun.get()) is not None:
        begun()


def read_in_thread(
    inner: Iterator[str], context: Context, begun: Callable[[], None] | None = None
) -> Generator[str]:
    """The pieces of `inner`, and `WAITING` while there is none. `inner` runs in `context`, which
    holds what the usage is booked to, and is read only as far as asked for. Its errors arrive
    here. `begun` is called, from the reading thread, once the answer has begun; at the latest
    with the first piece or the end, but not for an error."""
    cancel = Cancel()
    # True asks for the next piece, False ends the thread
    asked: queue.SimpleQueue[bool] = queue.SimpleQueue()
    answers: queue.SimpleQueue[tuple[str | None, BaseException | None]] = queue.SimpleQueue()
    closed = threading.Event()

    def read() -> None:
        _cancel.set(cancel)
        _begun.set(begun)
        pieces: Any = iter(inner)
        try:
            while asked.get():
                try:
                    piece = next(pieces, None)
                    answer_begun()
                    answers.put((piece, None))
                except BaseException as exc:  # Raised again by the reader below
                    answers.put((None, exc))
        finally:
            try:
                close = getattr(pieces, "close", None)
                if close is not None:
                    close()
            finally:
                closed.set()

    # Not `threads.spawn`: this is part of the call, not background work a test may hold back
    threading.Thread(target=context.run, args=(read,), daemon=True, name="claude-stream").start()
    try:
        while True:
            asked.put(True)
            while True:
                try:
                    piece, error = answers.get(timeout=HEARTBEAT)
                    break
                except queue.Empty:
                    yield WAITING
            if error is not None:
                raise error
            if piece is None:
                return
            yield piece
    finally:
        asked.put(False)  # First, so the thread ends whatever hanging up does
        cancel.set()
        closed.wait(CLOSE_WAIT)
