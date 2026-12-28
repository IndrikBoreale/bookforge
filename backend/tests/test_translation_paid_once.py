"""A batch translation pays only for what is used, and what is paid arrives (#558, #562, #563,
#567)."""

import threading

import pytest

from app.chapters import store as chapters
from app.chapters.models import ChapterUpdate
from app.costs import estimate
from app.errors import AppError
from app.llm import client as llm
from app.translation import batch as translation_batch
from tests.helpers import lost_batch
from tests.helpers import overview as helper
from tests.helpers.lost_batch import TEXT, poll, retranslate, start, texts

slug, translation, batch = helper.slug, helper.translation, lost_batch.batch


def code(response) -> tuple[int, str]:
    return response.status_code, response.json()["detail"]["code"]


def sent(batch) -> list[str]:
    return [request["custom_id"] for request in batch.requests]


def test_chapters_approved_in_the_translation_are_not_paid_again(client, translation, batch):
    poll(client, translation)
    assert estimate.estimate(translation, "translation").calls == 3
    chapters.mark_approved(translation, 1, "")
    assert estimate.estimate(translation, "translation").calls == 2
    job = start(client, translation).json()
    assert (sent(batch), job["chapters"]) == (["ch-2", "book"], {"2": "pending"})


def test_nothing_is_sent_once_every_chapter_is_approved(client, translation, batch):
    poll(client, translation)
    for number in (1, 2):
        chapters.mark_approved(translation, number, "")
    assert code(start(client, translation)) == (400, "translation.all_approved")
    assert len(batch.batches) == 1


def test_chapters_missing_after_a_stopped_start_get_their_texts(
    client, slug, translation, monkeypatch
):
    helper.add_chapter(slug)
    batch = lost_batch.Batch().install()

    def stop(*_args):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(translation_batch.chapters, "ensure_chapter", stop)
        with pytest.raises(KeyboardInterrupt):
            translation_batch.start_batch(translation)
    assert chapters.list_chapters(translation) == []
    job = poll(client, translation).json()
    assert (job["status"], job["chapters"]) == ("ended", {"1": "done", "2": "done"})
    assert [chapters.current_content(translation, n) for n in (1, 2)] == [TEXT, TEXT]
    assert len(batch.batches) == 1


@pytest.mark.parametrize("lost_first", [False, True])
def test_a_chapter_deleted_meanwhile_does_not_come_back(client, translation, batch, lost_first):
    if lost_first:
        batch.error = AppError(400, "batch.unknown")
        poll(client, translation)
    assert client.delete(f"/api/projects/{translation}/chapters/2").status_code == 204
    if lost_first:
        batch.error = None
        assert start(client, translation).json()["resumed_at"]
    job = poll(client, translation).json()
    assert (job["status"], job["chapters"], job["errors"]) == ("ended", {"1": "done"}, {})
    assert [c.number for c in chapters.list_chapters(translation)] == [1]


def test_a_chapter_title_typed_after_the_loss_stays(client, translation, batch):
    batch.error = AppError(400, "batch.unknown")
    poll(client, translation)
    chapters.update_chapter(translation, 1, ChapterUpdate(title="My title"))
    batch.error = None
    start(client, translation)
    poll(client, translation)
    assert [c.title for c in chapters.list_chapters(translation)] == ["My title", "Light"]
    assert (texts(translation), texts(translation, 2)) == (["translated"], ["translated"])


def test_a_chapter_is_not_translated_alone_and_in_a_batch(client, translation, batch):
    """Whichever comes second is refused while the first one waits for Claude."""
    poll(client, translation)
    second = []

    def other(act) -> None:
        thread = threading.Thread(target=lambda: second.append(act()))
        thread.start()
        thread.join(20)

    def alone(**_kwargs) -> str:
        if not second:
            other(lambda: start(client, translation))
            other(lambda: retranslate(client, translation))
        return '{"title": "", "text": "Alone."}'

    llm.set_llm(alone)
    assert retranslate(client, translation).status_code == 200
    assert [code(r) for r in second] == [(409, "translation.job_running")] * 2
    assert len(batch.batches) == 1

    second.clear()
    submit = batch.submit

    def slowly(requests):
        other(lambda: retranslate(client, translation, 2))
        return submit(requests)

    llm.set_batch(slowly, batch.poll)
    assert start(client, translation).status_code == 200
    assert [code(r) for r in second] == [(409, "translation.job_running")]


def test_two_chapters_can_be_translated_alone_at_the_same_time(client, translation, batch):
    poll(client, translation)
    second = []

    def alone(**_kwargs) -> str:
        if not second:
            second.append(None)
            thread = threading.Thread(
                target=lambda: second.append(retranslate(client, translation, 2))
            )
            thread.start()
            thread.join(20)
        return '{"title": "", "text": "Alone."}'

    llm.set_llm(alone)
    assert retranslate(client, translation).status_code == 200
    assert second[1].status_code == 200
