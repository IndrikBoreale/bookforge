"""Story Bible suggestions from a chapter (generation/extract.py): what a failed call leaves."""

import pytest

from app.bible import store as bible
from app.bible.models import EntityCreate
from app.costs import limits
from app.errors import AppError
from app.generation import pipeline
from tests.helpers.claude_sdk import FakeSdk
from tests.helpers.llm import FakeLLM


def propose(slug: str, name: str) -> None:
    bible.create_entity(
        slug,
        EntityCreate(
            type="character", name=name, description="", first_chapter=1, status="proposed"
        ),
    )


def names(slug: str) -> set[str]:
    return {e.name for e in bible.list_entities(slug)}


def found(*new: str) -> dict:
    items = [{"type": "character", "name": n, "aliases": [], "description": ""} for n in new]
    return {"entities": items}


def test_a_failed_call_keeps_the_old_suggestions(book, monkeypatch):
    propose(book, "Altvorschlag")
    FakeSdk(("{", "max_tokens")).install(monkeypatch)

    with pytest.raises(AppError):
        pipeline.extract_entities(book, 1)

    assert "Altvorschlag" in names(book)


def test_an_answer_replaces_the_old_suggestions_that_the_prompt_leaves_out(book):
    propose(book, "Altvorschlag")
    propose(book, "Wieder da")
    fake = FakeLLM({"entities": found("Wieder da", "Neu")}).install()

    assert pipeline.extract_entities(book, 1) == 2

    assert "Altvorschlag" not in fake.calls[0]["prompt"]
    assert "Wieder da" not in fake.calls[0]["prompt"].split("## ")[1]
    assert {"Wieder da", "Neu"} <= names(book) and "Altvorschlag" not in names(book)


def test_the_answer_has_room_for_thinking_at_medium_effort(book, monkeypatch):
    sdk = FakeSdk(('{"entities": []}', "end_turn")).install(monkeypatch)

    pipeline.extract_entities(book, 1)

    assert sdk.requests[0]["max_tokens"] == limits.limit("entity_extraction") == 16_000
