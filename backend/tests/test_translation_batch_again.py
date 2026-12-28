"""Starting a translation again after its batch was lost: the API is asked for it first, so what is
paid already is not paid twice."""

from datetime import UTC, datetime

import pytest

from app.chapters import store as chapters
from app.db import connect as global_db
from app.errors import AppError
from app.llm import client as llm
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import ProjectUpdate
from tests.helpers import lost_batch
from tests.helpers import overview as helper
from tests.helpers.lost_batch import Batch, poll, retranslate, start, texts

slug, translation, batch = helper.slug, helper.translation, lost_batch.batch


@pytest.fixture
def lost(client, translation, batch) -> Batch:
    """Another API key: the batch is there, but the API does not show it."""
    batch.error = AppError(400, "batch.unknown")
    assert poll(client, translation).json()["status"] == "failed"
    return batch


def test_starting_again_goes_on_with_a_batch_the_api_shows_again(client, translation, lost):
    lost.error = None  # The old key is back
    job = start(client, translation).json()
    assert (job["status"], job["chapters"]) == ("in_progress", {"1": "pending", "2": "pending"})
    assert job["resumed_at"] and not job["finished_at"]
    assert len(lost.batches) == 1  # Nothing is paid again
    assert start(client, translation).status_code == 409
    job = poll(client, translation).json()
    assert (job["status"], job["chapters"]) == ("ended", {"1": "done", "2": "done"})
    assert job["resumed_at"]  # The page still says so
    assert (texts(translation), texts(translation, 2)) == (["translated"], ["translated"])
    job = start(client, translation).json()
    assert (len(lost.batches), job["resumed_at"]) == (2, None)


def test_a_batch_goes_on_although_every_chapter_is_approved(client, translation, lost):
    """Its book details are paid, too (#563 leaves approved chapters out of new batches only)."""
    for number in (1, 2):
        chapters.mark_approved(translation, number, "Summary")
    assert start(client, translation).json()["detail"]["code"] == "translation.nothing_to_translate"
    lost.error = None
    assert start(client, translation).json()["resumed_at"]
    assert len(lost.batches) == 1


@pytest.mark.parametrize("code", ["batch.unknown", "batch.no_results"])
def test_starting_again_pays_for_a_new_batch_if_the_old_one_is_lost(
    client, translation, lost, code
):
    lost.error = AppError(400, code)
    job = start(client, translation).json()
    assert (job["status"], job["resumed_at"], len(lost.batches)) == ("in_progress", None, 2)


@pytest.mark.parametrize("code", ["llm.connection_error", "llm.no_api_key", "llm.overloaded"])
def test_nothing_is_paid_while_the_old_batch_cannot_be_asked(client, translation, lost, code):
    lost.error = AppError(502, code)
    response = start(client, translation)
    assert (response.status_code, response.json()["detail"]["code"]) == (502, code)
    assert len(lost.batches) == 1
    assert poll(client, translation).json()["status"] == "failed"
    lost.error = None
    assert start(client, translation).json()["resumed_at"]


def test_a_text_written_since_the_loss_stays_on_top(client, translation, lost):
    llm.set_llm(lambda **_: '{"title": "", "text": "Alone."}')
    assert retranslate(client, translation).status_code == 200
    lost.error = None
    job = start(client, translation).json()
    assert job["chapters"] == {"1": "done", "2": "pending"}
    poll(client, translation)
    assert chapters.current_content(translation, 1) == "Alone."
    assert (texts(translation), texts(translation, 2)) == (["translated"], ["translated"])


def test_an_older_text_does_not_keep_the_batch_away(client, translation, batch):
    poll(client, translation)
    batch.chapter = {"title": "", "text": "Second try."}
    assert start(client, translation).status_code == 200
    batch.error = AppError(400, "batch.unknown")
    poll(client, translation)
    batch.error = None
    assert start(client, translation).json()["chapters"] == {"1": "pending", "2": "pending"}
    poll(client, translation)
    assert chapters.current_content(translation, 1) == "Second try."


def test_an_answer_that_cannot_be_used_is_not_asked_for_again(client, translation, batch):
    """Only what was lost waits again."""
    with connect(translation) as conn:
        conn.execute(
            "UPDATE translation_jobs SET status = 'failed', finished_at = ?, chapters = ?,"
            " results = ?",
            (
                datetime.now(UTC).isoformat(),
                '{"1": "failed", "2": "failed"}',
                '{"1": "llm.refused"}',
            ),
        )
    assert start(client, translation).json()["chapters"] == {"1": "failed", "2": "pending"}


def test_book_details_filled_in_since_the_loss_stay(client, slug, translation, lost):
    """Without a batch the author enters them by hand. The title is the original's until then."""
    book = projects.get_project(translation).book.model_copy(update={"subtitle": "My subtitle"})
    projects.update_project(translation, ProjectUpdate(book=book))
    lost.book |= {"acknowledgements": "Thanks."}
    lost.error = None
    start(client, translation)
    poll(client, translation)
    project = projects.get_project(translation)
    assert (project.title, project.book.subtitle) == ("Fog", "My subtitle")
    assert project.book.acknowledgements == "Thanks."


def test_a_title_changed_since_the_loss_stays(client, translation, lost):
    projects.update_project(translation, ProjectUpdate(title="My title"))
    lost.error = None
    start(client, translation)
    poll(client, translation)
    assert projects.get_project(translation).title == "My title"


def test_book_details_arrive_although_the_original_is_damaged(client, slug, translation, lost):
    """Only the title depends on it: the project keeps its own."""
    title = projects.get_project(translation).title
    lost.error = None
    start(client, translation)
    (projects.project_dir(slug) / "project.yaml").write_text("title: [", "utf-8")
    job = poll(client, translation).json()
    assert (job["status"], job["errors"]) == ("ended", {})
    project = projects.get_project(translation)
    assert (project.title, project.book.subtitle) == (title, "A Novel")


def test_asking_for_the_old_batch_books_nothing(client, translation, lost):
    """On another computer `global.db` does not know the batch, so nothing marks it as booked."""
    lost.usage = {"input_tokens": 1000, "output_tokens": 50}
    with global_db() as conn:
        conn.execute("DELETE FROM llm_batch_calls")
    lost.error = None
    start(client, translation)
    assert booked() == 0
    poll(client, translation)
    assert booked() == 3  # Two chapters and the book details


def booked() -> int:
    with global_db() as conn:
        return conn.execute("SELECT COUNT(*) FROM llm_usage").fetchone()[0]
