"""M26: clarifying questions before a chapter draft."""

import pytest

from app.generation import context
from app.projects import store as projects
from tests.helpers.chapters import FakeClaude, sse
from tests.helpers.llm import FakeLLM
from tests.workflow import ready_to_write

QUESTIONS = [
    {
        "question": "Weiß Mara schon vom Verrat?",
        "options": ["Ja", "Nein", "Sie ahnt es"],
        "entity_name": "Mara",
        "entity_type": "character",
    },
    {
        "question": "Wo endet die Szene am Hafen?",
        "options": ["Am Steg", "In der Kneipe"],
        "entity_name": "Hafenkneipe",
        "entity_type": "place",
    },
    # Invalid: one option only, dropped
    {"question": "Regnet es?", "options": ["Ja"], "entity_name": None, "entity_type": None},
]


@pytest.fixture
def claude():
    fake = FakeLLM({"questions": lambda call: {"questions": fake.questions}}, fallback=FakeClaude())
    fake.questions = QUESTIONS
    return fake.install()


@pytest.fixture
def chapter(client, book):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Licht", "brief": "Abend"})
    return book


def url(slug, *rest):
    return "/".join([f"/api/projects/{slug}/chapters/1/questions", *map(str, rest)])


def test_ask_stores_valid_questions(client, chapter, claude):
    response = client.post(url(chapter))
    assert response.status_code == 200, response.text
    questions = response.json()
    assert [q["question"] for q in questions] == [
        QUESTIONS[0]["question"],
        QUESTIONS[1]["question"],
    ]
    assert questions[0]["options"] == ["Ja", "Nein", "Sie ahnt es"]
    assert questions[0]["answer"] is None
    assert "Abend" in claude.calls[-1]["prefix"]  # chapter context as cached prefix
    assert client.get(url(chapter)).json() == questions


def test_answers_go_into_the_chapter_context(client, chapter, claude):
    first = client.post(url(chapter)).json()[0]
    answered = client.patch(url(chapter, first["id"]), json={"answer": "Sie ahnt es"})
    assert answered.status_code == 200 and answered.json()["answer"] == "Sie ahnt es"

    project = projects.get_project(chapter)
    parts = dict(context.chapter_sections(project, 1))
    assert "Weiß Mara schon vom Verrat?" in parts["clarifications"]
    assert "Sie ahnt es" in parts["clarifications"]
    # A new round keeps answered questions and replaces the open ones
    claude.questions = [QUESTIONS[1]]
    again = client.post(url(chapter)).json()
    assert [q["answer"] for q in again] == ["Sie ahnt es", None]
    assert "Sie ahnt es" in claude.calls[-1]["prefix"]


def test_bible_answer_updates_or_creates_an_entry(client, chapter, claude):
    mara, harbour = client.post(url(chapter)).json()
    response = client.patch(
        url(chapter, mara["id"]), json={"answer": "Sie ahnt es", "target": "bible"}
    )
    assert response.status_code == 200
    entries = {e["name"]: e for e in client.get(f"/api/projects/{chapter}/bible").json()}
    note = "(Kapitel 1) Weiß Mara schon vom Verrat? → Sie ahnt es"
    assert entries["Mara Lindqvist"]["description"].endswith(f"\n{note}")
    # Claude reads the note with its question, too
    assert note in context.chapter_bible_text(projects.get_project(chapter), 1)
    assert response.json()["entity_id"] == entries["Mara Lindqvist"]["id"]

    client.patch(url(chapter, harbour["id"]), json={"answer": "In der Kneipe", "target": "bible"})
    entries = {e["name"]: e for e in client.get(f"/api/projects/{chapter}/bible").json()}
    assert entries["Hafenkneipe"]["type"] == "place"
    assert entries["Hafenkneipe"]["status"] == "confirmed"

    again = client.patch(url(chapter, mara["id"]), json={"answer": "Nein"})
    assert again.json()["detail"]["code"] == "clarify.answer_applied"


def test_bible_target_needs_an_entry_name(client, chapter, claude):
    claude.questions = [{**QUESTIONS[0], "entity_name": None, "entity_type": None}]
    question = client.post(url(chapter)).json()[0]
    response = client.patch(url(chapter, question["id"]), json={"answer": "Ja", "target": "bible"})
    assert response.json()["detail"]["code"] == "clarify.entity_required"
    named = client.patch(
        url(chapter, question["id"]),
        json={"answer": "Ja", "target": "bible", "entity_name": "Der Verrat"},
    )
    assert named.status_code == 200 and named.json()["entity_name"] == "Der Verrat"


def test_no_questions_once_the_chapter_has_text(client, chapter, claude):
    question = client.post(url(chapter)).json()[0]
    ready_to_write(client, chapter, 1)
    assert (
        sse(client.post(f"/api/projects/{chapter}/chapters/1/draft", json={}))[-1]["type"] == "done"
    )
    assert client.post(url(chapter)).json()["detail"]["code"] == "clarify.has_text"
    late = client.patch(url(chapter, question["id"]), json={"answer": "Ja"})
    assert late.json()["detail"]["code"] == "clarify.has_text"


def test_delete_and_missing_question(client, chapter, claude):
    question = client.post(url(chapter)).json()[0]
    assert client.delete(url(chapter, question["id"])).status_code == 204
    missing = client.patch(url(chapter, question["id"]), json={"answer": "Ja"})
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "clarify.question_not_found"


def test_clarify_estimate(client, chapter):
    estimate = client.get(
        f"/api/projects/{chapter}/costs/estimate", params={"action": "clarify", "chapter": 1}
    ).json()
    assert estimate["action"] == "clarify" and estimate["cost_usd"] > 0
