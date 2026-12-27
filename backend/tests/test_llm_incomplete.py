"""An answer that Claude did not finish is an error, never a text to store (M32)."""

import json

import pytest

from app.chapters import store as chapters
from app.errors import AppError
from app.generation import context, recap
from app.generation.prompts import T
from app.jobs import runner
from app.llm import client as llm
from app.llm import profiles
from app.llm.typed import batch_result
from app.projects import store as projects
from app.projects.models import ContextBudget, ProjectUpdate
from tests.helpers.chapters import CHAPTER_ONE, draft
from tests.helpers.claude_sdk import FakeSdk
from tests.helpers.long_book import write_book
from tests.helpers.threads import run_inline
from tests.workflow import accept, ready_to_write

ASK = {"system": "s", "prompt": "p"}
SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}
CODES = {
    "max_tokens": "llm.too_long",
    "model_context_window_exceeded": "llm.too_long",
    "refusal": "llm.refused",
    "schema_enforcement_failed": "llm.invalid_json",
}


def code_of(call) -> str:
    with pytest.raises(AppError) as caught:
        call()
    return caught.value.detail["code"]


@pytest.mark.parametrize(("stop_reason", "code"), CODES.items())
def test_every_kind_of_call_raises(monkeypatch, stop_reason, code):
    FakeSdk(("{}", stop_reason)).install(monkeypatch)
    text, structured = profiles.kwargs("draft"), profiles.kwargs("clarify")
    assert code_of(lambda: llm.complete(**ASK, **text)) == code
    assert code_of(lambda: llm.complete_json(**ASK, schema=SCHEMA, **structured)) == code
    assert code_of(lambda: list(llm.stream(**ASK, **text))) == code
    batch_id = llm.batch_submit([llm.batch_request("a", **ASK, schema=SCHEMA, **structured)])
    outcome = llm.batch_poll(batch_id)["results"]["a"]
    assert code_of(lambda: batch_result(outcome, dict)) == code


# --- Callers that used to take a cut answer ------------------------------------------------


def cut_calls(monkeypatch, is_cut, otherwise) -> FakeSdk:
    """Calls for which `is_cut(params)` stop in the middle of their text; the others are
    answered by the fake `otherwise`."""
    sdk = FakeSdk(("Mitten im Sa", "max_tokens")).install(monkeypatch)
    real = llm.anthropic_llm
    llm.set_llm(lambda **kw: real(**kw) if is_cut(kw) else otherwise(**kw))
    return sdk


def is_recap(call: dict) -> bool:
    return call["system"] == T["de"]["recap_system"]


def test_a_cut_recap_is_not_stored_and_the_summaries_go_out_in_full(monkeypatch, client, project):
    slug = project["slug"]
    budget = ContextBudget(recent_chapters=2, recap_every=3)
    projects.update_project(slug, ProjectUpdate(context=budget))
    write_book(slug, 9, words=20)
    sdk = cut_calls(monkeypatch, is_recap, lambda **kw: "unused")

    assert code_of(lambda: recap.refresh(slug, 9)) == "llm.too_long"

    assert len(sdk.requests) == 1, "asked again although the answer would be cut again"
    assert sdk.requests[0]["max_tokens"] == 6000
    text = context.chapter_context(projects.get_project(slug), 9, include_examples=False)
    assert "Mitten im Sa" not in text
    assert all(f"Zusammenfassung von Kapitel {n}" in text for n in range(1, 9))


def test_an_empty_recap_is_not_stored_either(client, project):
    slug = project["slug"]
    budget = ContextBudget(recent_chapters=2, recap_every=3)
    projects.update_project(slug, ProjectUpdate(context=budget))
    write_book(slug, 9, words=20)
    llm.set_llm(lambda **kw: " ")
    assert code_of(lambda: recap.refresh(slug, 9)) == "llm.empty"
    assert recap._stored(slug, 3) is None


def test_a_cut_recap_does_not_disturb_the_approval(monkeypatch, client, book, claude):
    budget = ContextBudget(recent_chapters=1, recap_every=1)
    projects.update_project(book, ProjectUpdate(context=budget))
    sdk = cut_calls(monkeypatch, is_recap, claude)
    llm.set_stream_llm(claude.stream)
    for number in (1, 2):
        client.post(f"/api/projects/{book}/chapters", json={"title": f"Kapitel {number}"})
        ready_to_write(client, book, number)
        draft(client, book, number)
        assert accept(client, book, number).json()["status"] == "approved"
    assert sdk.requests, "no recap was asked for"
    assert recap._stored(book, 1) is None
    assert all(c.summary for c in chapters.list_chapters(book))


def test_a_cut_summary_stops_the_import_until_it_is_resumed(monkeypatch, client):
    """The chapter stays open instead of handing a cut summary to every later volume."""
    run_inline(monkeypatch)
    runner._jobs.clear()
    series = client.post("/api/series", json={"title": "Saga", "genre": "fantasy"}).json()["slug"]
    answers = {"entities": []}
    system = T["de"]["summary_system"]

    def otherwise(**kw):
        return json.dumps(answers) if kw.get("schema") else "Zusammenfassung."

    sdk = cut_calls(monkeypatch, lambda kw: kw["system"] == system, otherwise)
    text = "Kapitel 1\n\n" + "Mara ging zum Hafen. " * 60
    imported = client.post(
        f"/api/series/{series}/volumes/import",
        files={"file": ("band.md", text.encode(), "text/markdown")},
        data={"title": "Band 1"},
    )
    slug = imported.json()["slug"]
    status = client.get(f"/api/projects/{slug}/import").json()
    assert (status["done"], status["running"], status["error"]) == (0, False, "llm.too_long")
    assert len(sdk.requests) == 1
    [chapter] = chapters.list_chapters(slug)
    assert (chapter.status == "approved", chapter.summary) == (False, "")

    llm.set_llm(otherwise)
    client.post(f"/api/projects/{slug}/import/resume")
    assert chapters.list_chapters(slug)[0].summary == "Zusammenfassung."
    runner._jobs.clear()


# --- Autopilot -------------------------------------------------------------------------


@pytest.fixture
def chapter(client, book, claude, monkeypatch):
    run_inline(monkeypatch)
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht"})
    ready_to_write(client, book, 1)
    return book


def autopilot(client, slug) -> dict:
    assert client.post(f"/api/projects/{slug}/chapters/1/autopilot").status_code == 200
    return client.get(f"/api/projects/{slug}/chapters/1/autopilot").json()["run"]


def test_a_cut_autopilot_draft_is_not_stored(monkeypatch, client, chapter, claude):
    sdk = cut_calls(monkeypatch, lambda kw: "schema" not in kw, claude)
    run = autopilot(client, chapter)
    assert (run["status"], run["error"]["code"]) == ("failed", "llm.too_long")
    assert len(sdk.requests) == 1
    assert chapters.list_versions(chapter, 1) == []


def test_a_cut_autopilot_passage_leaves_the_chapter_as_it_was(monkeypatch, client, chapter):
    chapters.add_version(chapter, 1, CHAPTER_ONE, "generated")
    quote = CHAPTER_ONE.strip().split(".")[0] + "."
    finding = {
        "source": "craft",
        "category": "show_tell",
        "severity": "high",
        "quote": quote,
        "comment": "Zu knapp.",
        "suggestion": "Zeigen.",
    }

    def otherwise(**kw):
        return json.dumps({"findings": [finding]})

    sdk = cut_calls(monkeypatch, lambda kw: "schema" not in kw, otherwise)
    run = autopilot(client, chapter)
    assert (run["status"], run["error"]["code"]) == ("failed", "llm.too_long")
    assert len(sdk.requests) == 1
    assert [v.kind for v in chapters.list_versions(chapter, 1)] == ["generated"]
    assert chapters.current_content(chapter, 1).strip() == CHAPTER_ONE.strip()
