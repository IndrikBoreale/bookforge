"""The chapter says which request runs for it, so a page that did not start it can lock (#434)."""

import pytest

from app.chapters import store as chapters
from app.errors import AppError
from app.generation import pipeline, writing
from app.llm import client as llm
from tests.helpers.chapters import FakeClaude, draft
from tests.helpers.llm import FakeLLM
from tests.workflow import accept, ready_to_write


class Watcher(FakeLLM):
    """Loads the chapter, as another page does, during every call; `fail` breaks the call."""

    def __init__(self, client, slug, fail=None):
        self.seen, self.fail = [], fail
        self.load = lambda: client.get(f"/api/projects/{slug}/chapters/1").json()["running"]
        super().__init__(fallback=self.answer)
        self.claude = FakeClaude()
        self.stream = self.claude.stream

    def answer(self, **kwargs):
        self.seen.append(self.load())
        if self.fail:
            raise self.fail
        return self.claude(**kwargs)


@pytest.fixture
def chapter(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht"})
    return f"/api/projects/{book}/chapters/1"


FAILURES = [None, AppError(502, "llm.empty"), RuntimeError("unexpected")]


@pytest.mark.parametrize("fail", FAILURES, ids=["done", "llm error", "crash"])
def test_a_scene_plan_shows_while_it_is_generated(client, book, chapter, fail):
    assert client.get(chapter).json()["running"] is None
    watcher = Watcher(client, book, fail).install()
    try:
        response = client.post(f"{chapter}/beats")
        assert (response.status_code == 200) == (fail is None)
        assert fail or response.json()["running"] is None
    except RuntimeError as crash:
        assert crash is fail
    assert watcher.seen == ["beats"]
    assert client.get(chapter).json()["running"] is None


@pytest.mark.parametrize("fail", FAILURES, ids=["done", "llm error", "crash"])
def test_an_approval_shows_while_it_runs(client, book, chapter, fail):
    draft(client, book, 1)
    watcher = Watcher(client, book, fail).install()
    try:
        response = accept(client, book, 1)
        assert (response.status_code == 200) == (fail is None)
        assert fail or response.json()["running"] is None
    except RuntimeError as crash:
        assert crash is fail
    assert watcher.seen[0] == "approve"
    assert client.get(chapter).json()["running"] is None


def test_an_approval_shows_until_the_chapter_is_accepted(client, book, chapter, monkeypatch):
    """Else a page would unlock the text of a chapter that is accepted a moment later."""
    draft(client, book, 1)
    seen = []
    mark_approved = chapters.mark_approved

    def marked(*args, **kwargs):
        seen.append(client.get(chapter).json()["running"])
        approved = mark_approved(*args, **kwargs)
        seen.append(client.get(chapter).json()["running"])
        return approved

    monkeypatch.setattr(chapters, "mark_approved", marked)
    assert accept(client, book, 1).status_code == 200
    assert seen == ["approve", "approve"]


def test_a_refused_request_leaves_the_running_one(client, book, chapter):
    with pipeline.chapter_guard(book, 1, "beats"):
        assert client.post(f"{chapter}/beats").json()["detail"]["code"] == "chapter.busy"
        assert client.get(chapter).json()["running"] == "beats"
        client.post(f"/api/projects/{book}/chapters", json={"title": "Danach"})
        other = client.get(f"/api/projects/{book}/chapters/2").json()
        assert other["running"] is None
    assert client.get(chapter).json()["running"] is None


def test_a_draft_shows_while_it_is_written(client, book, chapter):
    """So a page opened meanwhile joins it (test_writing_job.py)."""
    ready_to_write(client, book, 1)
    seen = []

    def stream(**kwargs):
        seen.append(client.get(chapter).json()["running"])
        yield "Mara"

    llm.set_stream_llm(stream)
    list(writing.stream_draft(book, 1))
    assert seen == ["draft"]
    assert client.get(chapter).json()["running"] is None


def test_the_running_request_is_read_before_the_chapter(client, book, chapter, monkeypatch):
    """A request that ends in between must not leave the old chapter with nothing running."""
    order = []
    running, get_chapter = pipeline.running_request, chapters.get_chapter
    monkeypatch.setattr(
        pipeline, "running_request", lambda *a: order.append("running") or running(*a)
    )
    monkeypatch.setattr(chapters, "get_chapter", lambda *a: order.append("get") or get_chapter(*a))
    chapters.get_detail(book, 1)
    assert order[:2] == ["running", "get"]


def test_a_scene_plan_is_not_stored_while_claude_writes_one(client, book, claude):
    chapter = f"/api/projects/{book}/chapters/1"
    client.post(f"/api/projects/{book}/chapters", json={"title": "Eins", "brief": "Abend"})
    with pipeline.chapter_guard(book, 1, "beats"):
        # Claude's answer would replace it for good
        refused = client.patch(chapter, json={"beats": "Von Hand."})
        assert refused.json()["detail"]["code"] == "chapter.busy"
        assert client.patch(chapter, json={"brief": "Morgen"}).status_code == 200
    assert client.patch(chapter, json={"beats": "Von Hand."}).json()["beats"] == "Von Hand."
