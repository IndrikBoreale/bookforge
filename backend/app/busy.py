"""In-process "already running" guards: at most one run per key at a time."""

import threading
from collections.abc import Hashable, Iterator
from contextlib import contextmanager

from app.errors import conflict


class Busy:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._keys: set[Hashable] = set()

    def claim(self, key: Hashable) -> bool:
        """Mark `key` as running; False if it already runs."""
        with self._lock:
            if key in self._keys:
                return False
            self._keys.add(key)
            return True

    def acquire(self, key: Hashable, code: str, **params) -> None:
        """Like `claim`, but raises the conflict `code` if the key already runs."""
        if not self.claim(key):
            raise conflict(code, **params)

    def release(self, key: Hashable) -> None:
        with self._lock:
            self._keys.discard(key)

    @contextmanager
    def guard(self, key: Hashable, code: str, **params) -> Iterator[None]:
        self.acquire(key, code, **params)
        try:
            yield
        finally:
            self.release(key)

    def __contains__(self, key: Hashable) -> bool:
        with self._lock:
            return key in self._keys

    def __bool__(self) -> bool:
        with self._lock:
            return bool(self._keys)
