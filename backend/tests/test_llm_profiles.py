"""Call profiles (`app/llm/profiles.py`): every profile resolves, key calls keep their
model and effort."""

from typing import get_args

import pytest

from app.config import get_settings
from app.generation import pipeline
from app.learning import service as learning
from app.llm import profiles
from app.llm.client import Effort
from app.outline import prompts as outline_prompts
from app.timeline import prompts as timeline_prompts
from tests.helpers.chapters import draft
from tests.workflow import accept


def test_every_profile_resolves_to_a_configured_model_and_valid_effort():
    configured = {
        get_settings().bookforge_model_writer,
        get_settings().bookforge_model_analysis,
        get_settings().bookforge_model_review,
        get_settings().bookforge_model_fast,
        get_settings().bookforge_model_check,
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
                "profile": name,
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
    monkeypatch.setenv("BOOKFORGE_MODEL_REVIEW", "claude-test-review")
    monkeypatch.setenv("BOOKFORGE_MODEL_FAST", "claude-test-fast")
    get_settings.cache_clear()
    yield "claude-test-writer", "claude-test-analysis", "claude-test-review"
    get_settings.cache_clear()


def test_key_calls_send_the_expected_model_and_effort(client, book, claude, distinct_models):
    writer, _analysis, review = distinct_models

    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht", "brief": "Abend"})
    client.post(f"/api/projects/{book}/chapters/1/beats")
    assert _sent(claude.calls[0]) == (writer, "medium")  # scene plan

    claude.calls.clear()
    draft(client, book, 1)
    assert _sent(claude.stream_calls[0]) == (writer, "high")
    entity_calls = [c for c in claude.calls if c.get("schema") and "entities" in str(c["schema"])]
    assert entity_calls
    assert _sent(entity_calls[0]) == ("claude-test-fast", "medium")

    claude.calls.clear()
    pipeline.chapter_summary(book, 1, "de")
    assert _sent(claude.calls[0]) == (review, "low")


def test_approval_runs_tracking_on_review_and_learning_on_analysis(
    client, book, claude, distinct_models
):
    _writer, analysis, review = distinct_models
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht", "brief": "Abend"})
    draft(client, book, 1)
    draft(client, book, 1, feedback="Mehr Dialog, weniger Beschreibung.")
    claude.calls.clear()
    assert accept(client, book, 1).json()["status"] == "approved"

    # Summary, tracking and timeline share one call (generation/approval.py)
    shared = [c for c in claude.calls if outline_prompts.T["de"]["track_system"] in c["system"]]
    assert shared and timeline_prompts.T["de"]["propose_system"] in shared[0]["system"]
    assert {_sent(c) for c in shared} == {(review, "low")}
    by_system = {c["system"]: _sent(c) for c in claude.calls}
    assert by_system[learning.SYSTEM["de"]] == (analysis, "medium")
