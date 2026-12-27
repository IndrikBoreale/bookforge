"""Shared by the tests of refused batch parts (M32): what Claude refuses and answers."""

from app.errors import AppError
from tests.helpers.llm import FakeBatch, FakeLLM

TEXTS = {
    1: "Mara stieg zum Leuchtturm. Sie sah das Licht.",
    2: "Jonas wartete am Steg. Der Sturm kam vom Meer.",
}


def refusing(*custom_ids: str, **kwargs) -> FakeBatch:
    batch = FakeBatch(**kwargs).install()
    batch.fail = set(custom_ids)
    return batch


def answering(answer=None) -> FakeLLM:
    """Direct calls: `answer`, else the offline fake's JSON for the schema."""
    return FakeLLM(fallback=None if answer is None else lambda **kwargs: answer).install()


def set_budget(client, slug, limit):
    client.put(f"/api/projects/{slug}/costs/budget", json={"limit_usd": limit})


def refuse(**kwargs):
    raise AppError(422, "llm.refused")
