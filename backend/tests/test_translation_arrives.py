"""What a batch translation has paid for arrives, and nothing the author did meanwhile is undone
(#562, #567)."""

import pytest

from app.chapters import store as chapters
from app.chapters.models import ChapterUpdate
from app.errors import AppError
from app.translation import batch as translation_batch
from tests.helpers import lost_batch
from tests.helpers import overview as helper
from tests.helpers.lost_batch import TEXT, poll, start, texts

slug, translation, batch = helper.slug, helper.translation, lost_batch.batch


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
