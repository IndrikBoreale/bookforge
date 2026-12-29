"""The thread that reads Claude's stream (llm/reading.py): what it passes on, and how it ends."""

import threading
import time

import pytest

from app.costs import tracker
from app.costs.tracker import connect
from app.errors import AppError
from app.llm import client as llm
from app.llm.reading import WAITING, current_cancel
from tests.helpers.claude_server import START, claude_server, end, text
from tests.helpers.threads import PATIENCE

CALL = {"system": "s", "prompt": "p"}
OVERLOADED = {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}


def rows():
    with connect() as conn:
        found = conn.execute("SELECT project, action, input_tokens, output_tokens FROM llm_usage")
        return [tuple(row) for row in found]


def wait_for(condition, seconds=PATIENCE):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.01)
    return condition()


def pieces_of(stream):
    return [piece for piece in stream if piece != WAITING]


def test_a_complete_answer_is_booked_with_its_final_usage(client, monkeypatch):
    with claude_server(monkeypatch, [START, *text("Mara ", "wartet."), *end("end_turn")]):
        with tracker.usage_context(project="p1", action="draft"):
            stream = llm.stream(**CALL)
        assert pieces_of(stream) == ["Mara ", "wartet."]
    assert rows() == [("p1", "draft", 1000, 50)]


@pytest.mark.parametrize(
    ("ending", "code"),
    [
        (end("refusal"), "llm.refused"),
        (end("max_tokens"), "llm.too_long"),
        ([OVERLOADED], "llm.api_error"),
    ],
    ids=["refusal", "max_tokens", "error"],
)
def test_the_reader_gets_the_text_and_then_the_error(client, monkeypatch, ending, code):
    received = []
    events = [START, *text("Mara"), *ending]
    with claude_server(monkeypatch, events), pytest.raises(AppError) as raised:
        for piece in llm.stream(**CALL):
            received.append(piece)
    assert "".join(received) == "Mara"
    assert raised.value.detail["code"] == code
    assert len(rows()) == 1


def test_a_call_cancelled_before_claude_answers_ends_with_its_first_event(client, monkeypatch):
    """There is no answer to hang up on yet, so the reader is free first. What the call cost is
    booked as soon as Claude tells."""
    with claude_server(monkeypatch, [START]) as api:
        api.answering.clear()
        with tracker.usage_context(project="p1", action="draft"):
            stream = llm.stream(**CALL)
        assert next(stream) == WAITING
        assert api.silent.acquire(timeout=PATIENCE)
        started = time.monotonic()
        stream.close()
        assert time.monotonic() - started < PATIENCE, "closing waited for Claude's answer"
        assert rows() == []

        api.answering.set()
        assert api.hung_up.acquire(timeout=PATIENCE), "the connection stays open"
        assert wait_for(rows)
    assert rows() == [("p1", "draft", 1000, 1)]


def test_a_call_cancelled_between_the_headers_and_the_first_event_is_booked(client, monkeypatch):
    """Claude has the prompt by then, and only the first event says what that costs."""
    with claude_server(monkeypatch, [START]) as api:
        api.starting.clear()
        with tracker.usage_context(project="p1", action="draft"):
            stream = llm.stream(**CALL)
        assert next(stream) == WAITING
        assert api.silent.acquire(timeout=PATIENCE)
        time.sleep(0.2)  # The headers have arrived
        started = time.monotonic()
        stream.close()
        assert time.monotonic() - started < PATIENCE, "closing waited for Claude's answer"

        api.starting.set()
        assert api.hung_up.acquire(timeout=PATIENCE), "the connection stays open"
        assert wait_for(rows)
    assert rows() == [("p1", "draft", 1000, 1)]


def test_the_stream_is_read_only_as_far_as_asked_for(client):
    """As a plain generator is: what is booked after a cancel is what the reader got."""
    read = []

    def stream(**kwargs):
        for piece in ("eins", "zwei", "drei"):
            read.append(piece)
            yield piece

    llm.set_stream_llm(stream)
    pieces = llm.stream(**CALL)
    assert next(pieces) == "eins"
    time.sleep(0.05)
    assert read == ["eins"]
    pieces.close()


def test_a_failing_hang_up_still_ends_the_call(client):
    ended = threading.Event()

    def broken():
        raise RuntimeError("no way to hang up")

    def stream(**kwargs):
        try:
            with current_cancel().ends_with(broken):
                yield "Mara"
        finally:
            ended.set()

    llm.set_stream_llm(stream)
    pieces = llm.stream(**CALL)
    assert next(pieces) == "Mara"
    with pytest.raises(RuntimeError):
        pieces.close()
    assert ended.wait(PATIENCE)


def test_every_stream_has_its_own_cancel(client):
    ended = threading.Semaphore(0)

    def stream(**kwargs):
        if current_cancel().wait(PATIENCE):
            ended.release()
        yield "zu Ende"

    llm.set_stream_llm(stream)
    first, second = llm.stream(**CALL), llm.stream(**CALL)
    assert [next(first), next(second)] == [WAITING, WAITING]
    first.close()
    assert ended.acquire(timeout=PATIENCE)
    assert not ended.acquire(timeout=0.1), "the other stream was cancelled, too"
    second.close()
    assert ended.acquire(timeout=PATIENCE)
