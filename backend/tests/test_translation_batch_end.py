"""How a batch translation ends when the API does not answer as expected: every job ends, no text is
taken over twice, and nothing locks the translation for good."""

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from app.chapters import store as chapters
from app.errors import AppError
from app.llm import client as llm
from app.projects import store as projects
from app.projects.db import connect
from app.translation import batch as translation_batch
from tests.helpers import overview as helper
from tests.helpers.llm import FakeBatch
from tests.helpers.overview import add_chapter, step

slug, translation = helper.slug, helper.translation

BOOK = {"title": "Fog", "subtitle": "A Novel", "acknowledgements": "", "about_author": ""}
TEXT = "Mara kept the light."


class Batch(FakeBatch):
    """One chapter answer and one book answer; `error` is raised by every poll."""

    def __init__(self, **book) -> None:
        super().__init__(self._answer)
        self.book, self.chapter = BOOK | book, {"title": "Light", "text": TEXT}
        self.error: AppError | None = None

    def _answer(self, custom_id: str, _params: dict) -> dict:
        return self.book if custom_id == "book" else self.chapter

    def poll(self, batch_id: str) -> dict:
        if self.error:
            raise self.error
        return super().poll(batch_id)


@pytest.fixture
def batch(client, slug, translation) -> Batch:
    """A batch with two chapters that was just submitted."""
    add_chapter(slug)
    batch = Batch().install()
    assert start(client, translation).status_code == 200
    return batch


def start(client, slug: str):
    return client.post(f"/api/projects/{slug}/translation/start")


def poll(client, slug: str):
    return client.get(f"/api/projects/{slug}/translation/job")


def retranslate(client, slug: str, number: int = 1):
    url = f"/api/projects/{slug}/translation/chapters/{number}/retranslate"
    return client.post(url, json={})


def texts(slug: str, number: int = 1) -> list[str]:
    return [v.kind for v in chapters.list_versions(slug, number)]


def assert_failed(client, slug: str) -> None:
    job = poll(client, slug).json()
    assert (job["status"], job["chapters"]) == ("failed", {"1": "failed", "2": "failed"})
    assert job["finished_at"]
    # The chapters are there, but empty: the overview neither waits nor takes them for translated
    assert [c.version_count for c in chapters.list_chapters(slug)] == [0, 0]
    assert step(client, slug) == ("translation_failed", None)


def test_a_batch_the_api_does_not_know_ends_the_job(client, translation, batch):
    batch.error = AppError(400, "llm.model_not_found", model="")
    assert_failed(client, translation)

    batch.error = None
    assert start(client, translation).status_code == 200
    assert step(client, translation) == ("translation_running", None)
    assert poll(client, translation).json()["status"] == "ended"
    assert (texts(translation), len(batch.batches)) == (["translated"], 2)
    assert step(client, translation) == ("chapter_approval", 1)


def test_after_a_lost_batch_a_chapter_can_be_translated_on_its_own(client, translation, batch):
    batch.error = AppError(400, "llm.model_not_found", model="")
    assert retranslate(client, translation).status_code == 409
    poll(client, translation)
    llm.set_llm(lambda **_: '{"title": "", "text": "Alone."}')
    assert retranslate(client, translation).status_code == 200
    assert step(client, translation) == ("translation_failed", None)  # Chapter 2 is still empty
    assert retranslate(client, translation, 2).status_code == 200
    assert step(client, translation) == ("chapter_approval", 1)


def test_a_batch_older_than_its_results_ends_the_job(client, translation, batch):
    """The API still knows the batch then, but has no results; the real client fails on that."""
    with connect(translation) as conn:
        old = (datetime.now(UTC) - timedelta(days=29)).isoformat()
        conn.execute("UPDATE translation_jobs SET created_at = ?", (old,))
    polls = batch.polls
    assert_failed(client, translation)
    assert batch.polls == polls


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "llm.no_api_key"),
        (400, "llm.auth_failed"),
        (400, "llm.permission_denied"),
        (429, "llm.rate_limited"),
        (502, "llm.api_error"),
        (502, "llm.connection_error"),
        (503, "llm.overloaded"),
    ],
)
def test_an_error_that_can_pass_keeps_the_job(client, translation, batch, status, code):
    batch.error = AppError(status, code)
    assert poll(client, translation).json()["detail"]["code"] == code
    assert start(client, translation).status_code == 409  # Nothing is paid twice meanwhile
    assert retranslate(client, translation).status_code == 409
    batch.error = None
    assert poll(client, translation).json()["status"] == "ended"
    assert texts(translation) == ["translated"]


def test_the_batch_ends_without_its_original(client, slug, translation, batch):
    (projects.project_dir(slug) / "project.yaml").write_text("title: [", "utf-8")
    assert poll(client, translation).json()["status"] == "ended"
    assert texts(translation) == ["translated"]


def test_an_empty_book_title_keeps_the_title_of_the_project(client, translation, batch):
    """Issue 551."""
    title = projects.get_project(translation).title
    batch.book = BOOK | {"title": "  "}
    job = poll(client, translation).json()
    assert (job["status"], job["errors"]) == ("ended", {})
    project = projects.get_project(translation)
    assert (project.title, project.book.subtitle) == (title, "A Novel")
    poll(client, translation)
    assert texts(translation) == ["translated"]


@pytest.mark.parametrize("change", [{"title": "x" * 201}, {"subtitle": "x" * 301}])
def test_book_details_that_do_not_fit_end_the_job(client, translation, batch, change):
    batch.book = BOOK | change
    job = poll(client, translation).json()
    assert (job["status"], list(job["errors"])) == ("ended", ["book"])
    assert job["chapters"] == {"1": "done", "2": "done"}
    assert texts(translation) == ["translated"]


def test_a_chapter_title_that_does_not_fit_keeps_the_text(client, translation, batch):
    before = chapters.get_chapter(translation, 1).title
    batch.chapter = {"title": "x" * 201, "text": TEXT}
    assert poll(client, translation).json()["chapters"] == {"1": "done", "2": "done"}
    assert (chapters.get_chapter(translation, 1).title, texts(translation)) == (
        before,
        ["translated"],
    )


def test_an_unexpected_error_fails_only_its_part(client, translation, batch, monkeypatch, caplog):
    add_version = chapters.add_version

    def broken(slug, number, *args, **kwargs):
        if number == 1:
            raise TypeError("unexpected")
        return add_version(slug, number, *args, **kwargs)

    monkeypatch.setattr(chapters, "add_version", broken)
    job = poll(client, translation).json()
    assert (job["status"], job["chapters"]) == ("ended", {"1": "failed", "2": "done"})
    assert "Traceback" in caplog.text


def test_a_take_over_that_was_cut_off_goes_on_where_it_was(client, translation, batch, monkeypatch):
    """A full disk or a locked file passes: the paid texts stay, each is taken over once."""
    add_version, full = chapters.add_version, [2]

    def on_a_full_disk(slug, number, *args, **kwargs):
        if number in full:
            raise sqlite3.OperationalError("database or disk is full")
        return add_version(slug, number, *args, **kwargs)

    monkeypatch.setattr(chapters, "add_version", on_a_full_disk)
    for _ in range(2):
        with pytest.raises(sqlite3.OperationalError):
            poll(client, translation)
    add_version(translation, 1, "My own words.", "edited")
    full.clear()
    job = poll(client, translation).json()
    assert (job["status"], job["chapters"]) == ("ended", {"1": "done", "2": "done"})
    assert sorted(texts(translation)) == ["edited", "translated"]
    assert chapters.current_content(translation, 1) == "My own words."
    assert texts(translation, 2) == ["translated"]


def test_the_job_is_stored_before_its_chapters(client, translation, monkeypatch):
    """Stopped in between, an empty chapter without a job would look as if nobody translated it."""

    def stopped(*_args):
        raise RuntimeError("stopped")

    monkeypatch.setattr(chapters, "ensure_chapter", stopped)
    Batch().install()
    with pytest.raises(RuntimeError):
        translation_batch.start_batch(translation)
    job = translation_batch.running_job(translation)
    assert job is not None and job.chapters == {"1": "pending"}
    assert start(client, translation).status_code == 409
