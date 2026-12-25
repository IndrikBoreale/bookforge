"""What meets a chapter that is being written, or whose writing is just starting (#439)."""

import io
import json
import zipfile

import pytest

from app.backup import auto, swap
from app.chapters import store as chapters
from app.errors import AppError
from app.generation import pipeline, writing
from app.jobs import threads
from tests.helpers.chapters import draft
from tests.helpers.threads import hold
from tests.helpers.writing import FIRST, REST, PausedClaude, events, until, wait_until_free
from tests.workflow import ready_to_write


@pytest.fixture
def chapter(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht"})
    ready_to_write(client, book, 1)
    return f"/api/projects/{book}/chapters/1"


def code(call) -> str:
    with pytest.raises(AppError) as refused:
        call()
    return refused.value.detail["code"]


def test_a_backup_made_meanwhile_knows_nothing_of_the_writing(client, book, chapter):
    """The record changes with every start and end: an archive that is being packed would not match
    its manifest, and a restored one would tell of a restart that never was."""
    claude = PausedClaude().install()
    page = events(writing.stream_draft(book, 1))
    until(page, "text")
    name = client.post(f"/api/projects/{book}/backups").json()["name"]
    claude.finish.set()
    until(page, "done")
    data = auto.backup_path(book, name).read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert "project/jobs/writing.json" not in zf.namelist()
        listed = json.loads(zf.read("manifest.json"))["files"]
    assert "jobs/writing.json" not in [file["path"] for file in listed]
    url = f"/api/projects/{book}/backups/{name}/restore"
    assert client.post(url, json={"mode": "replace"}).status_code == 200
    detail = client.get(chapter).json()
    assert (detail["version_count"], detail["unfinished"]) == (0, None)


def test_a_page_that_joins_a_start_does_not_get_the_end_of_the_run_before(
    client, book, chapter, monkeypatch
):
    draft(client, book, 1)
    seen, prepare = [], pipeline.prepare

    def joined_meanwhile(order):
        assert client.get(chapter).json()["running"] == "draft"
        seen.append(code(lambda: writing.join(book, 1)))
        return prepare(order)

    monkeypatch.setattr(pipeline, "prepare", joined_meanwhile)
    until(events(writing.stream_draft(book, 1)), "done")
    assert seen == ["chapter.not_writing"]


@pytest.mark.parametrize("action", ["delete", "reopen", "reopen_plan", "forget", "restore"])
def test_nothing_starts_while_the_chapter_is_taken_away(client, book, chapter, monkeypatch, action):
    """Checked and done in one go: a start waits until it is over."""
    started = []

    def start_meanwhile(*args, **kwargs):
        # From another thread, as another request does
        threads.spawn(lambda: started.append(writing.stream_draft(book, 1)), name="start")
        threads.threading.Event().wait(0.3)
        assert started == [] and (book, 1) not in pipeline.BUSY
        raise AppError(409, "test.stop")

    if action == "restore":
        name = client.post(f"/api/projects/{book}/backups").json()["name"]
        monkeypatch.setattr(swap, "replacing", start_meanwhile)
        url = f"/api/projects/{book}/backups/{name}/restore"
        response = client.post(url, json={"mode": "replace"})
    elif action == "forget":
        monkeypatch.setattr(writing, "_forget", start_meanwhile)
        response = client.delete(f"{chapter}/writing")
    else:
        name = {"delete": "delete_chapter"}.get(action, action)
        monkeypatch.setattr(chapters, name, start_meanwhile)
        path = {"reopen": "/reopen", "reopen_plan": "/plan/reopen"}.get(action)
        response = client.post(chapter + path) if path else client.delete(chapter)
    assert response.json()["detail"]["code"] == "test.stop"
    for _ in range(500):
        if started:
            break
        threads.threading.Event().wait(0.01)
    until(events(started[0]), "done")


def test_a_failed_start_frees_the_chapter_even_if_its_record_cannot_be_removed(
    client, book, chapter, monkeypatch
):
    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(threads, "spawn", fail)
    monkeypatch.setattr(writing, "_forget", fail)
    with pytest.raises(OSError):
        writing.stream_draft(book, 1)
    assert (book, 1) not in pipeline.BUSY


def test_an_old_end_is_not_replayed(client, book, chapter, monkeypatch):
    draft(client, book, 1)
    monkeypatch.setattr(writing, "recent", lambda status, finished: False)
    assert code(lambda: writing.join(book, 1)) == "chapter.not_writing"


def test_a_held_back_run_can_be_cancelled_before_it_begins(client, book, chapter, monkeypatch):
    claude, pending = PausedClaude().install(), hold(monkeypatch)
    page = events(writing.stream_draft(book, 1))
    writing.cancel(book, 1)
    pending[0]()
    until(page, "cancelled")
    wait_until_free(book, 1)
    assert claude.stream_calls == [] and FIRST + REST not in client.get(chapter).json()["content"]
