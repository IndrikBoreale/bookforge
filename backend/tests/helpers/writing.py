"""A chapter written in the background, under the control of a test."""

import json
import threading
import time
from collections.abc import Iterator

from app.generation import pipeline
from app.llm import client as llm
from tests.helpers.chapters import FakeClaude
from tests.helpers.threads import PATIENCE

FIRST, REST = "Mara steigt hinauf. ", "Sie zündet die Lampe an."


class PausedClaude(FakeClaude):
    """Writes FIRST, then waits for `finish`; `silent` keeps even FIRST back. The search for names
    waits for `extract`. `ended` tells that nobody reads the answer any more."""

    def __init__(self, silent: bool = False) -> None:
        super().__init__()
        self.silent = silent
        self.asked, self.finish = threading.Event(), threading.Event()
        self.extracting, self.extract, self.ended = (threading.Event() for _ in range(3))
        self.extract.set()

    def install(self) -> "PausedClaude":
        llm.set_llm(self)
        llm.set_stream_llm(self.stream)
        return self

    def __call__(self, **kwargs):
        if "entities" in (kwargs.get("schema") or {}).get("properties", {}):
            self.extracting.set()
            assert self.extract.wait(PATIENCE)
        return super().__call__(**kwargs)

    def stream(self, **kwargs):
        self.stream_calls.append(kwargs)
        self.asked.set()
        try:
            if not self.silent:
                yield FIRST
            while not self.finish.wait(0.02):
                yield ""
            yield (FIRST if self.silent else "") + REST
        finally:
            self.ended.set()


def events(stream: Iterator[str]) -> Iterator[dict]:
    """The events a page sees, without the signs of life. Gives up instead of waiting forever."""
    deadline = time.monotonic() + PATIENCE
    for block in stream:
        assert time.monotonic() < deadline, "the writing neither goes on nor ends"
        if block.startswith("data: "):
            yield json.loads(block[6:])


def until(stream: Iterator[dict], kind: str, **values) -> list[dict]:
    """Reads up to the first event of the type (with these values); fails if none comes."""
    read = []
    for event in stream:
        read.append(event)
        if event["type"] == kind and values.items() <= event.items():
            return read
    raise AssertionError(f"no {kind} {values} in {read}")


def wait_until_free(slug: str, number: int, seconds: float = PATIENCE) -> None:
    deadline = time.monotonic() + seconds
    while (slug, number) in pipeline.BUSY:
        assert time.monotonic() < deadline, "chapter.busy although nothing runs"
        time.sleep(0.01)
