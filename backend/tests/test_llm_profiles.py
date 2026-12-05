"""Call profiles (`app/llm/profiles.py`): every profile resolves, key calls keep their
model and effort."""

from typing import get_args

import pytest

from app.config import get_settings
from app.generation import pipeline
from app.llm import profiles
from app.llm.client import Effort
from tests.helpers.chapters import draft


def test_every_profile_resolves_to_a_configured_model_and_valid_effort():
    configured = {
        get_settings().bookforge_model_writer,
        get_settings().bookforge_model_analysis,
        get_settings().bookforge_model_review,
        get_settings().bookforge_model_fast,
    }
    for name, profile in profiles.PROFILES.items():
        assert profile.effort in get_args(Effort), name
        if profile.role is None:
            with pytest.raises(ValueError):
                profiles.model(name)
            assert profiles.kwargs(name, "chosen")["model"] == "chosen"
        else:
            assert profiles.model(name) in configured, name
            assert profiles.kwargs(name) == {
                "model": profiles.model(name),
                "effort": profile.effort,
            }


def test_profile_models_follow_settings_overrides(monkeypatch):
    monkeypatch.setenv("BOOKFORGE_MODEL_FAST", "claude-test-fast")
    get_settings.cache_clear()
    try:
        assert profiles.model("autofix_locate") == "claude-test-fast"
    finally:
        get_settings.cache_clear()


def _sent(call: dict) -> tuple[str, str]:
    return call["model"], call["effort"]


@pytest.fixture
def distinct_models(monkeypatch):
    """Writer and analysis share a default model; distinct names make the checks meaningful."""
    monkeypatch.setenv("BOOKFORGE_MODEL_WRITER", "claude-test-writer")
    monkeypatch.setenv("BOOKFORGE_MODEL_ANALYSIS", "claude-test-analysis")
    get_settings.cache_clear()
    yield "claude-test-writer", "claude-test-analysis"
    get_settings.cache_clear()


def test_key_calls_send_the_same_model_and_effort_as_before(client, book, claude, distinct_models):
    writer, analysis = distinct_models

    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht", "brief": "Abend"})
    client.post(f"/api/projects/{book}/chapters/1/beats")
    assert _sent(claude.calls[0]) == (writer, "medium")  # scene plan

    claude.calls.clear()
    draft(client, book, 1)
    assert _sent(claude.stream_calls[0]) == (writer, "high")
    entity_calls = [c for c in claude.calls if c.get("schema") and "entities" in str(c["schema"])]
    assert entity_calls
    assert _sent(entity_calls[0]) == (analysis, "low")

    claude.calls.clear()
    pipeline.chapter_summary(book, 1, "de")
    assert _sent(claude.calls[0]) == (analysis, "low")
