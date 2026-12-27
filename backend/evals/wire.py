"""The seam between the app and the API: requests are taken from, and answers handed back to,
the app's own functions.

- `capture(task)` runs an app function against a stub of the SDK and returns the request it
  would have sent, exactly as shipped.
- `replay(text)` lets the same function run again and gives it the stored answer, so the app's
  own parsing and storing produce what is graded.
"""

import copy
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, field
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import anthropic

from app.errors import AppError

NO_USAGE = {
    "input": 0,
    "output": 0,
    "cache_read": 0,
    "cache_write_5m": 0,
    "cache_write_1h": 0,
}
# What an answer counts as. "error" says nothing about the model and is asked again.
OK, REFUSED, TRUNCATED, INVALID, ERROR = "ok", "refused", "truncated", "invalid", "error"
# Only an answer Claude ended itself is one. Any other stop reason, also one that is new, is not.
_STOPS = {
    "end_turn": OK,
    "stop_sequence": OK,
    "refusal": REFUSED,
    "max_tokens": TRUNCATED,
}


@dataclass
class Answer:
    status: str
    text: str = ""
    model: str = ""
    stop_reason: str | None = None
    usage: dict[str, int] = field(default_factory=lambda: dict(NO_USAGE))
    seconds: float | None = None  # None in a batch: its waiting time says nothing
    cost: float = 0.0
    error: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def usage_of(usage: Any) -> dict[str, int]:
    """The usage values of a message; cache writes without a breakdown count as 5-minute."""

    def value(source: Any, name: str) -> int:
        return int(getattr(source, name, None) or 0)

    split = getattr(usage, "cache_creation", None)
    total = value(usage, "cache_creation_input_tokens")
    long = value(split, "ephemeral_1h_input_tokens")
    return {
        "input": value(usage, "input_tokens"),
        "output": value(usage, "output_tokens"),
        "cache_read": value(usage, "cache_read_input_tokens"),
        "cache_write_5m": max(0, total - long),
        "cache_write_1h": long,
    }


def answer_of(message: Any, seconds: float | None = None) -> Answer:
    status = _STOPS.get(message.stop_reason, INVALID)
    text = "".join(b.text for b in message.content if b.type == "text").strip()
    return Answer(
        status, text, message.model, message.stop_reason, usage_of(message.usage), seconds
    )


class NoSecondAnswer(Exception):
    """The app asked again (e.g. after an invalid answer), but one answer was recorded."""


class StubClient:
    """Stands in for `anthropic.Anthropic`: notes each request, answers the first `answers`."""

    def __init__(self, text: str, answers: int = 1) -> None:
        self.text = text
        self.answers = answers
        self.requests: list[dict[str, Any]] = []
        self.beta = self.messages = self

    def _message(self, params: dict[str, Any]) -> SimpleNamespace:
        self.requests.append(copy.deepcopy(params))
        if len(self.requests) > self.answers:
            raise NoSecondAnswer
        usage = SimpleNamespace(input_tokens=0, output_tokens=0)
        block = SimpleNamespace(type="text", text=self.text)
        return SimpleNamespace(
            content=[block], stop_reason="end_turn", model=params["model"], usage=usage
        )

    def create(self, **params: Any) -> SimpleNamespace:
        return self._message(params)

    @contextmanager
    def stream(self, **params: Any) -> Iterator[Any]:
        yield _StubStream(self._message(params))


class _StubStream:
    def __init__(self, message: SimpleNamespace) -> None:
        self.current_message_snapshot = message
        self.text_stream = iter([message.content[0].text])

    def __iter__(self) -> Iterator[Any]:
        return iter([SimpleNamespace(type="message_start")])

    def get_final_message(self) -> SimpleNamespace:
        return self.current_message_snapshot


@contextmanager
def replay(text: str, answers: int = 1) -> Iterator[StubClient]:
    """Inside the block the app's next Claude call (or the next `answers`) is answered with
    `text`; nothing is sent."""
    stub = StubClient(text, answers)
    with patch.object(anthropic, "Anthropic", lambda **_: stub):
        yield stub


def capture(task: Callable[[], object]) -> dict[str, Any]:
    """The first request `task` would send. The app may refuse the stub's empty answer."""
    return capture_all(task, 1)[0]


def capture_all(task: Callable[[], object], count: int) -> list[dict[str, Any]]:
    """The first `count` requests `task` would send."""
    logging.disable(logging.WARNING)  # what the app says about the empty answer is of no interest
    try:
        with replay("{}", count) as stub, suppress(AppError, NoSecondAnswer):
            task()
    finally:
        logging.disable(logging.NOTSET)
    if len(stub.requests) < count:
        raise RuntimeError(f"The app function did not call Claude ({count} calls expected).")
    requests = stub.requests[:count]
    for params in requests:
        # A refusal must show up as one, not as the answer of another model
        params.pop("fallbacks", None)
    return requests
