"""M32: a passage in several variants. The first goes out alone and writes the chapter context to
the prompt cache, the others follow as soon as Claude begins to answer it."""

import threading
import time

import pytest

from app.chapters.models import PassageRequest
from app.errors import AppError
from app.generation import passage, pipeline
from app.llm import client as llm
from app.llm.reading import answer_begun
from tests.helpers.chapters import CHAPTER_ONE, draft, sse
from tests.helpers.claude_server import START, claude_server, end, text
from tests.helpers.threads import HOLD, PATIENCE


@pytest.fixture
def chapter(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Licht", "brief": "Abend"})
    draft(client, book, 1)
    return book


def request(variants=3) -> PassageRequest:
    return PassageRequest(content=CHAPTER_ONE, start=0, end=20, variants=variants)


class Variants:
    """A stream per variant: `sent` lists the variants whose request went out. The first one
    begins to answer once `begin` is set, and writes once `write` is, or fails with `error`."""

    def __init__(self, error: AppError | None = None):
        self.sent: list[int] = []
        self.error = error
        self.begin, self.write = threading.Event(), threading.Event()
        self.all_sent = threading.Event()

    def __call__(self, **kwargs):
        n = next(i for i in (1, 2, 3) if f"Variante {i} von" in kwargs["prompt"])
        self.sent.append(n)
        if len(self.sent) == 3:
            self.all_sent.set()
        if n == 1:
            self.begin.wait(HOLD)
            if self.error:
                raise self.error
            answer_begun()
            self.write.wait(HOLD)
        yield f"Text {n}"


def events_of(slug, number=1, **kwargs):
    return passage.stream_passage(slug, number, request(**kwargs))


def test_the_others_start_when_the_first_begins_to_answer_not_when_it_writes(chapter):
    fake = Variants()
    llm.set_stream_llm(fake)
    events = events_of(chapter)
    assert next(events) == passage.ALIVE  # Claude is silent, the page stays connected
    assert fake.sent == [1]
    fake.begin.set()
    while not fake.all_sent.is_set():
        next(events)
    assert fake.sent[0] == 1 and sorted(fake.sent) == [1, 2, 3]
    fake.write.set()
    done = list(events)[-1]
    assert all(f"Text {n}" in done for n in (1, 2, 3))


def test_a_slow_first_start_holds_the_others_back_only_for_a_while(chapter, monkeypatch):
    monkeypatch.setattr(passage, "START_WAIT", 0.05)
    fake = Variants()
    llm.set_stream_llm(fake)
    events = events_of(chapter)
    deadline = time.monotonic() + PATIENCE
    while not fake.all_sent.is_set() and time.monotonic() < deadline:
        next(events)
    assert fake.all_sent.is_set() and not fake.begin.is_set()
    fake.begin.set()
    fake.write.set()
    assert '"type": "done"' in list(events)[-1]


def test_an_error_of_the_first_ends_the_rewrite_before_the_others_cost_anything(chapter):
    fake = Variants(error=AppError(503, "llm.overloaded"))
    fake.begin.set()
    llm.set_stream_llm(fake)
    started = time.monotonic()
    events = [e for e in events_of(chapter) if e != passage.ALIVE]
    assert time.monotonic() - started < PATIENCE
    assert len(events) == 1 and "llm.overloaded" in events[0]
    time.sleep(0.1)
    assert fake.sent == [1]
    pipeline.claim_chapter(chapter, 1)  # The chapter is free again
    pipeline.release_chapter(chapter, 1)


def test_a_cancel_while_the_first_is_silent_sends_no_other(chapter):
    fake = Variants()
    llm.set_stream_llm(fake)
    events = events_of(chapter)
    next(events)
    started = time.monotonic()
    events.close()
    assert time.monotonic() - started < PATIENCE
    fake.begin.set()
    fake.write.set()
    time.sleep(0.1)
    assert fake.sent == [1]
    pipeline.claim_chapter(chapter, 1)
    pipeline.release_chapter(chapter, 1)


def test_an_error_of_another_variant_ends_the_rewrite_too(chapter):
    def stream(**kwargs):
        if "Variante 1 von" not in kwargs["prompt"]:
            raise AppError(422, "llm.refused")
        yield "Text"

    llm.set_stream_llm(stream)
    assert "llm.refused" in list(events_of(chapter))[-1]


def test_with_the_real_client_the_first_event_starts_the_others(chapter, monkeypatch):
    """Claude thinks for a long time before the first text, so the others must not wait for it."""
    with claude_server(monkeypatch, [START]) as api:
        api.starting.clear()
        events = events_of(chapter)
        next(events)
        assert api.silent.acquire(timeout=PATIENCE)  # the first one waits for its first event
        assert not api.silent.acquire(timeout=0.3), "another variant was sent already"
        api.starting.set()
        for _ in range(3):  # all three are being answered, none has written a word
            assert api.silent.acquire(timeout=PATIENCE)
        events.close()


def test_with_the_real_client_the_variants_arrive(client, chapter, monkeypatch):
    with claude_server(monkeypatch, [START, *text("Es ", "dämmert."), *end("end_turn")]):
        body = request().model_dump()
        last = sse(client.post(f"/api/projects/{chapter}/chapters/1/passage", json=body))[-1]
    assert last["type"] == "done" and last["variants"] == ["Es dämmert."] * 3
