"""A streamed answer the author cancels ends at once, not when Python collects garbage (#438)."""

import gc
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn

from app.costs.tracker import connect
from app.generation import pipeline
from app.llm import client as llm
from app.llm.fake import SLOW_MARK, fake_stream_llm
from tests.helpers.chapters import CHAPTER_ONE
from tests.workflow import ready_to_write

DRAFT = {"feedback": SLOW_MARK}
PASSAGE = {"content": CHAPTER_ONE, "start": 0, "end": 43, "instruction": SLOW_MARK, "variants": 2}


@pytest.fixture
def server(client):
    """The app on a real server: the test client never disconnects early."""
    with socket.create_server(("127.0.0.1", 0)) as sock:
        config = uvicorn.Config(
            client.app, lifespan="off", log_level="warning", timeout_graceful_shutdown=1
        )
        uvicorn_server = uvicorn.Server(config)
        thread = threading.Thread(target=uvicorn_server.run, args=([sock],), daemon=True)
        thread.start()
        yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        uvicorn_server.should_exit = True
        thread.join(5)


@pytest.fixture
def no_garbage_collection():
    gc.disable()
    yield
    gc.enable()


def booked():
    with connect() as conn:
        rows = conn.execute("SELECT project, chapter, action FROM llm_usage").fetchall()
    return [tuple(row) for row in rows]


def cancel_after_first_text(url, data):
    with httpx.stream("POST", url, json=data, timeout=10) as response:
        for line in response.iter_lines():
            if '"type": "text"' in line:
                return
    raise AssertionError("the stream ended without text")


@pytest.mark.parametrize(
    ("path", "data", "calls"),
    [("draft", DRAFT, 1), ("passage", PASSAGE, 2)],
    ids=["draft", "passage"],
)
def test_cancelled_stream_frees_the_chapter_and_books_its_usage(
    client, book, claude, server, no_garbage_collection, path, data, calls
):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Ankunft"})
    ready_to_write(client, book, 1)
    before = client.get(f"/api/projects/{book}/chapters/1").json()
    llm.set_stream_llm(fake_stream_llm)

    cancel_after_first_text(f"{server}/api/projects/{book}/chapters/1/{path}", data)

    expected = [(book, 1, path)] * calls
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline and ((book, 1) in pipeline.BUSY or booked() != expected):
        time.sleep(0.02)
    assert (book, 1) not in pipeline.BUSY, "chapter.busy although nothing runs"
    assert booked() == expected
    assert client.get(f"/api/projects/{book}/chapters/1").json() == before


def test_the_usage_is_booked_before_the_chapter_is_free(client, book, claude):
    """So the budget check of the next call already counts the cancelled one."""
    client.post(f"/api/projects/{book}/chapters", json={"title": "Ankunft"})
    ready_to_write(client, book, 1)
    busy_at_booking = []

    def stream(**kwargs):
        try:
            yield "Mara"
        finally:
            busy_at_booking.append((book, 1) in pipeline.BUSY)

    llm.set_stream_llm(stream)
    events = pipeline.stream_draft(book, 1)
    assert any('"type": "text"' in event for event in events)
    events.close()
    assert busy_at_booking == [True]


def test_every_event_stream_closes_its_generator():
    api = Path(pipeline.__file__).parents[1] / "api"
    users = [p.name for p in api.glob("*.py") if "StreamingResponse" in p.read_text("utf-8")]
    assert users == ["_stream.py"], "use EventStream from app/api/_stream.py"
