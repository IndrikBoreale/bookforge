"""An answer that Claude did not finish is an error, never a text to store (M32)."""

import json

import pytest

from app.chapters import store as chapters
from app.db import connect
from app.errors import AppError
from app.generation import context, pipeline, recap
from app.generation.prompts import T
from app.jobs import runner
from app.llm import client as llm
from app.llm import profiles
from app.llm.typed import batch_result
from app.projects import store as projects
from app.projects.models import ContextBudget, ProjectUpdate
from app.series import recap as series_recap
from tests.helpers.chapters import CHAPTER_ONE, draft
from tests.helpers.claude_sdk import FakeSdk
from tests.helpers.claude_server import START, claude_server
from tests.helpers.claude_server import text as text_events
from tests.helpers.long_book import write_book
from tests.helpers.threads import run_inline
from tests.workflow import accept, ready_to_write

ASK = {"system": "s", "prompt": "p"}
SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}
CODES = {
    None: "llm.connection_error",
    "pause_turn": "llm.invalid_json",
    "max_tokens": "llm.too_long",
    "model_context_window_exceeded": "llm.too_long",
    "refusal": "llm.refused",
    "schema_enforcement_failed": "llm.invalid_json",
}


def usage_rows() -> list[dict]:
    with connect() as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM llm_usage ORDER BY id")]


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


@pytest.mark.parametrize("events", [[START, *text_events("Mitten im Sa")], [START], []])
def test_an_answer_that_just_ends_is_a_lost_connection(monkeypatch, events):
    """The server closes the answer without a stop reason and without an error (real SDK)."""
    call = profiles.kwargs("draft")
    with claude_server(monkeypatch, events, ends_early=True):
        assert code_of(lambda: llm.complete(**ASK, **call)) == "llm.connection_error"
        assert code_of(lambda: list(llm.stream(**ASK, **call))) == "llm.connection_error"
    rows = usage_rows()
    # Nothing was billed before the first event. Else the output is estimated from the text.
    tokens = {3 if len(events) > 1 else 1}
    assert [row["stop_reason"] for row in rows] == ["aborted"] * (2 if events else 0)
    assert {row["output_tokens"] for row in rows} == (tokens if events else set())


def test_only_a_finished_answer_counts(monkeypatch):
    call = profiles.kwargs("draft")
    FakeSdk(("Text", "stop_sequence")).install(monkeypatch)
    assert llm.complete(**ASK, **call) == "Text"
    FakeSdk(("Text", "some_future_reason")).install(monkeypatch)
    assert code_of(lambda: llm.complete(**ASK, **call)) == "llm.invalid_json"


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


def test_an_empty_answer_is_never_a_text(client, project):
    """So no caller of `llm.complete` can store it (style guideline, summaries, drafts)."""
    llm.set_llm(lambda **kw: " \n")
    assert code_of(lambda: llm.complete(**ASK, **profiles.kwargs("style_guideline"))) == "llm.empty"


def test_an_empty_volume_summary_keeps_the_stored_one(client):
    series = client.post("/api/series", json={"title": "Saga", "genre": "fantasy"}).json()["slug"]
    volume = client.post(f"/api/series/{series}/volumes/next", json={"title": "Band 1"}).json()
    write_book(volume["slug"], 1, words=20)
    series_recap.set_summary(series, volume["slug"], "Was bisher geschah.", generated=False)
    llm.set_llm(lambda **kw: "")
    assert code_of(lambda: series_recap.generate_summary(series, volume["slug"])) == "llm.empty"
    assert series_recap.get_summary(series, volume["slug"]).summary == "Was bisher geschah."


def test_an_approval_without_a_summary_can_be_repeated(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Ankunft"})
    ready_to_write(client, book, 1)
    draft(client, book, 1)

    def no_summary(**kw):
        if "summary" not in (kw.get("schema") or {}).get("properties", {}):
            return claude(**kw)
        return json.dumps({"summary": " "})

    no_summary.splits_approval = True
    llm.set_llm(no_summary)
    refused = accept(client, book, 1)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (502, "llm.empty")
    chapter = client.get(f"/api/projects/{book}/chapters/1").json()
    assert (chapter["status"], chapter["summary"], chapter["running"]) == ("auto_checked", "", None)
    assert (book, 1) not in pipeline.BUSY

    llm.set_llm(claude)
    approved = client.post(f"/api/projects/{book}/chapters/1/approve")
    assert (approved.status_code, approved.json()["status"]) == (200, "approved")
    assert approved.json()["summary"]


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


@pytest.mark.parametrize(
    ("answer", "code"), [(("Mitten im Sa", "max_tokens"), "too_long"), (("", "end_turn"), "empty")]
)
def test_an_unusable_summary_stops_the_import_until_it_is_resumed(
    monkeypatch, client, answer, code
):
    """The chapter stays open instead of handing a cut summary to every later volume."""
    run_inline(monkeypatch)
    runner._jobs.clear()
    series = client.post("/api/series", json={"title": "Saga", "genre": "fantasy"}).json()["slug"]
    answers = {"entities": []}
    system = T["de"]["summary_system"]

    def otherwise(**kw):
        return json.dumps(answers) if kw.get("schema") else "Zusammenfassung."

    sdk = cut_calls(monkeypatch, lambda kw: kw["system"] == system, otherwise)
    sdk.answer = lambda params: answer
    text = "Kapitel 1\n\n" + "Mara ging zum Hafen. " * 60
    imported = client.post(
        f"/api/series/{series}/volumes/import",
        files={"file": ("band.md", text.encode(), "text/markdown")},
        data={"title": "Band 1"},
    )
    slug = imported.json()["slug"]
    status = client.get(f"/api/projects/{slug}/import").json()
    assert (status["done"], status["running"], status["error"]) == (0, False, f"llm.{code}")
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
