"""A streamed answer the author cancels ends at once: not when Python collects garbage (#438), and
not when Claude, still thinking, sends its first text (#448). A passage is cancelled by its page
going away, a chapter text only by the author (#439): a page that goes away leaves it running."""

import gc
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn

from app.costs.tracker import connect
from app.generation import pipeline, writing
from app.llm import client as llm
from app.llm.fake import SLOW_MARK, fake_stream_llm, prose
from tests.helpers.chapters import CHAPTER_ONE
from tests.helpers.claude_server import START, claude_server
from tests.helpers.threads import PATIENCE
from tests.workflow import ready_to_write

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
    with httpx.stream("POST", url, json=data, timeout=PATIENCE) as response:
        for line in response.iter_lines():
            if '"type": "text"' in line:
                return
    raise AssertionError("the stream ended without text")


def wait_until_free(slug, seconds):
    deadline = time.monotonic() + seconds
    while (slug, 1) in pipeline.BUSY:
        assert time.monotonic() < deadline, "chapter.busy although nothing runs"
        time.sleep(0.02)


def wait_until_booked(expected):
    # Calls that book at once on a loaded computer may take longer than the chapter waits
    deadline = time.monotonic() + PATIENCE
    while time.monotonic() < deadline and booked() != expected:
        time.sleep(0.02)
    assert booked() == expected


def test_a_page_that_goes_away_leaves_the_draft_running(client, book, claude, server):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Ankunft"})
    ready_to_write(client, book, 1)
    llm.set_stream_llm(fake_stream_llm)
    cancel_after_first_text(f"{server}/api/projects/{book}/chapters/1/draft", {})
    wait_until_free(book, PATIENCE)
    chapter = client.get(f"/api/projects/{book}/chapters/1").json()
    assert (chapter["version_count"], chapter["content"]) == (1, prose())
    assert booked()[0] == (book, 1, "draft")


def test_cancelled_passage_frees_the_chapter_and_books_its_usage(
    client, book, claude, server, no_garbage_collection
):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Ankunft"})
    ready_to_write(client, book, 1)
    before = client.get(f"/api/projects/{book}/chapters/1").json()
    llm.set_stream_llm(fake_stream_llm)

    cancel_after_first_text(f"{server}/api/projects/{book}/chapters/1/passage", PASSAGE)

    wait_until_free(book, 1)
    wait_until_booked([(book, 1, "passage")] * 2)
    assert client.get(f"/api/projects/{book}/chapters/1").json() == before


@pytest.mark.parametrize(
    ("path", "calls"), [("draft", 1), ("passage", 2)], ids=["draft", "passage"]
)
def test_a_stream_cancelled_while_claude_thinks_does_not_wait_for_the_answer(
    client, book, claude, server, no_garbage_collection, monkeypatch, path, calls
):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Ankunft"})
    ready_to_write(client, book, 1)
    chapter = f"/api/projects/{book}/chapters/1"
    before = client.get(chapter).json()
    thinking = {"type": "thinking", "thinking": "", "signature": ""}
    events = [START, {"type": "content_block_start", "index": 0, "content_block": thinking}]

    with claude_server(monkeypatch, events) as api:
        data = PASSAGE if path == "passage" else {}
        with httpx.stream(
            "POST", f"{server}{chapter}/{path}", json=data, timeout=PATIENCE
        ) as response:
            next(response.iter_lines())
            assert all(api.silent.acquire(timeout=PATIENCE) for _ in range(calls)), "never asked"
        if path == "draft":
            assert not api.hung_up.acquire(timeout=0.5), "Claude stopped because the page left"
            assert client.post(f"{chapter}/writing/cancel").status_code == 204
        deadline = time.monotonic() + PATIENCE
        for _ in range(calls):
            left = max(0, deadline - time.monotonic())
            assert api.hung_up.acquire(timeout=left), "Claude goes on thinking for nobody"
        wait_until_free(book, PATIENCE)
        wait_until_booked([(book, 1, path)] * calls)

    assert client.get(chapter).json() == before


def test_the_usage_is_booked_before_the_chapter_is_free(client, book, claude):
    """So the budget check of the next call already counts the cancelled one."""
    client.post(f"/api/projects/{book}/chapters", json={"title": "Ankunft"})
    ready_to_write(client, book, 1)
    busy_at_booking = []

    def stream(**kwargs):
        try:
            yield "Mara"
            while True:
                yield ""
        finally:
            busy_at_booking.append((book, 1) in pipeline.BUSY)

    llm.set_stream_llm(stream)
    events = writing.stream_draft(book, 1)
    assert any('"type": "text"' in event for event in events)
    writing.cancel(book, 1)
    assert '"type": "cancelled"' in list(events)[-1]
    assert busy_at_booking == [True]


def test_every_event_stream_closes_its_generator():
    api = Path(pipeline.__file__).parents[1] / "api"
    users = [p.name for p in api.glob("*.py") if "StreamingResponse" in p.read_text("utf-8")]
    assert users == ["_stream.py"], "use EventStream from app/api/_stream.py"
