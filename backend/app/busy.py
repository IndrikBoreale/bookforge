"""In-process "already running" guards: at most one run per key at a time."""

import threading
from collections.abc import Hashable, Iterator
from contextlib import contextmanager

from app.errors import conflict


class Busy:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        # What runs for each key, None if the claim does not say
        self._keys: dict[Hashable, str | None] = {}

    def claim(self, key: Hashable, what: str | None = None) -> bool:
        """Mark `key` as running; False if it already runs."""
        with self._lock:
            if key in self._keys:
                return False
            self._keys[key] = what
            return True

    def acquire(self, key: Hashable, code: str, what: str | None = None, **params) -> None:
        """Like `claim`, but raises the conflict `code` if the key already runs."""
        if not self.claim(key, what):
            raise conflict(code, **params)

    def release(self, key: Hashable) -> None:
        with self._lock:
            self._keys.pop(key, None)

    @contextmanager
    def guard(self, key: Hashable, code: str, what: str | None = None, **params) -> Iterator[None]:
        self.acquire(key, code, what, **params)
        try:
            yield
        finally:
            self.release(key)

    def what(self, key: Hashable) -> str | None:
        """What `claim` said runs for the key; None also if nothing runs."""
        with self._lock:
            return self._keys.get(key)

    def __contains__(self, key: Hashable) -> bool:
        with self._lock:
            return key in self._keys

    def __bool__(self) -> bool:
        with self._lock:
            return bool(self._keys)
