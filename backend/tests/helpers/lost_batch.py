"""A batch translation whose API does not answer as expected, and what the tests ask of it."""

import pytest

from app.chapters import store as chapters
from app.errors import AppError
from tests.helpers.llm import FakeBatch
from tests.helpers.overview import add_chapter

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
