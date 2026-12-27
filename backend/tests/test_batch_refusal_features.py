"""M32: each Batch API feature asks a refused part once more and keeps the finished ones."""

import json

import pytest

from app.beta_readers import store as beta_store
from app.beta_readers.models import PersonaCreate
from app.book import review_batch, review_chunks
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.errors import AppError
from app.jobs import runner
from app.llm import fake as offline
from tests.helpers.autofix import chapter as written_chapter
from tests.helpers.autofix import edit, finding, review
from tests.helpers.llm import FakeBatch, FakeLLM
from tests.helpers.threads import run_inline

TEXTS = {
    1: "Mara stieg zum Leuchtturm. Sie sah das Licht.",
    2: "Jonas wartete am Steg. Der Sturm kam vom Meer.",
}


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    run_inline(monkeypatch)
    monkeypatch.setattr(review_batch, "POLL_SECONDS", 0)
    runner._jobs.clear()
    yield
    runner._jobs.clear()


@pytest.fixture
def written(client, project):
    slug = project["slug"]
    for number, text in TEXTS.items():
        client.post(f"/api/projects/{slug}/chapters", json={"brief": f"Kapitel {number}"})
        client.put(f"/api/projects/{slug}/chapters/{number}/content", json={"content": text})
    return slug


def refusing(*custom_ids: str, **kwargs) -> FakeBatch:
    batch = FakeBatch(**kwargs).install()
    batch.fail = set(custom_ids)
    return batch


def answering(answer=None) -> FakeLLM:
    """Direct calls: `answer`, else the offline fake's JSON for the schema."""
    return FakeLLM(fallback=None if answer is None else lambda **kwargs: answer).install()


def run_review(client, slug):
    url = f"/api/projects/{slug}/book/review/job"
    client.post(url, json={"continuity": True, "batch": True})
    assert client.get(url).json()["status"] == "done"
    return client.get(f"/api/projects/{slug}/book/review").json()


def logic_calls(fake: FakeLLM) -> list:
    return [c for c in fake.calls if "findings" in (c.get("schema") or {}).get("properties", {})]


def test_whole_book_review(client, written):
    refusing("book-review")
    fake = answering()
    assert run_review(client, written)["continuity_error"] is None
    assert len(logic_calls(fake)) == 1


def test_whole_book_review_in_parts_keeps_the_finished_parts(client, written, monkeypatch):
    monkeypatch.setattr(review_chunks, "needs_parts", lambda book, bible: True)
    monkeypatch.setattr(review_chunks, "PART_WORDS", 1)
    batch = refusing("book-review-part-2")

    def refuse(**kwargs):
        raise AppError(422, "llm.refused")

    fake = FakeLLM(fallback=refuse).install()
    assert run_review(client, written)["continuity_error"]["code"] == "llm.refused"
    # The next run polls the same batch: nothing is asked again
    assert run_review(client, written)["continuity_error"]["code"] == "llm.refused"
    assert len(fake.calls) == 1 and len(batch.batches) == 1


def test_craft_reviews(client, written):
    refusing("ch-2")
    fake = answering()
    client.post(f"/api/projects/{written}/craft/job")
    assert client.get(f"/api/projects/{written}/craft/job").json()["done"] == 2
    assert len(fake.calls) == 1


def test_content_notes(client, written):
    refusing("ch-2")
    fake = answering()
    client.post(f"/api/projects/{written}/content-notes/job")
    assert client.get(f"/api/projects/{written}/content-notes").json()["todo"] == []
    assert len(fake.calls) == 1


@pytest.mark.parametrize("name", ["craft", "content-notes"])
def test_a_chapter_changed_meanwhile_is_not_asked_again(client, written, monkeypatch, name):
    batch = refusing("ch-2", pending=1)
    fake = answering()

    def edited_while_waiting(_seconds):
        url = f"/api/projects/{written}/chapters/2/content"
        client.put(url, json={"content": "Alles neu."})

    monkeypatch.setattr("time.sleep", edited_while_waiting)
    client.post(f"/api/projects/{written}/{name}/job")
    assert batch.polls == 2 and fake.calls == []


@pytest.fixture
def translation(client):
    response = client.post("/api/projects", json={"title": "Die Nebelküste", "genre": "fantasy"})
    source = response.json()["slug"]
    for text in TEXTS.values():
        chapter = chapters.create_chapter(source, ChapterCreate(brief="Brief"))
        chapters.add_version(source, chapter.number, text, "manual")
        chapters.mark_approved(source, chapter.number, "A summary.")
    response = client.post(f"/api/projects/{source}/translations", json={})
    assert response.status_code == 201, response.text
    return source, response.json()["slug"]


def translations(custom_id, params):
    if custom_id == "book":
        return {"title": "Coast", "subtitle": "", "acknowledgements": "", "about_author": ""}
    return {"title": "", "text": f"In English: {custom_id}"}


def translate(client, target) -> dict:
    url = f"/api/projects/{target}/translation"
    client.post(f"{url}/start")
    return client.get(f"{url}/job").json()


def test_translation(client, translation):
    _source, target = translation
    refusing("ch-2", "book", answer=translations)

    def answer(**kwargs):
        if "text" in kwargs["schema"]["properties"]:
            return json.dumps({"title": "", "text": "Asked directly."})
        return json.dumps(translations("book", {}))

    fake = FakeLLM(fallback=answer).install()
    job = translate(client, target)
    assert job["chapters"] == {"1": "done", "2": "done"} and job["errors"] == {}
    assert chapters.current_content(target, 2) == "Asked directly."
    assert len(fake.calls) == 2


def test_translation_of_a_changed_chapter_stays_refused(client, translation):
    source, target = translation
    refusing("book", answer=translations, pending=1)
    fake = answering()
    translate(client, target)
    client.patch(f"/api/projects/{source}", json={"title": "Die neue Küste"})
    job = client.get(f"/api/projects/{target}/translation/job").json()
    assert job["errors"] == {"book": "llm.refused"} and fake.calls == []


def test_translation_over_budget_fails_with_a_text_without_numbers(client, translation):
    _source, target = translation
    refusing("ch-2", answer=translations, pending=1)
    fake = answering()
    translate(client, target)
    client.put(f"/api/projects/{target}/costs/budget", json={"limit_usd": 0.0})
    job = client.get(f"/api/projects/{target}/translation/job").json()
    assert job["errors"] == {"2": "batch.budget_exceeded"} and fake.calls == []
    assert job["chapters"]["1"] == "done"


def test_propose_all(client, book, claude):
    written_chapter(client, book)
    findings = [finding([1], explanation=f"Befund {n}.") for n in range(5)]
    _fixer, issues = review(client, book, claude, findings)
    proposal = {"edits": [edit("p1", "Sie schaltete das Licht ein.")], "needs_author": False}
    second = issues[1]["id"]
    batch = refusing(f"issue-{second}", answer=lambda custom_id, params: proposal)
    fake = answering(json.dumps(proposal))
    base = f"/api/projects/{book}/autofix"
    client.post(f"{base}/propose-all")
    job = client.get(f"{base}/job").json()
    assert set(job["states"].values()) == {"done"}
    assert len(fake.calls) == 1 and len(batch.batches) == 1


def test_beta_readers_recaps_and_reactions(client, translation):
    source, _target = translation
    beta_store.create_persona(source, PersonaCreate(name="Lena", portrait="Liest viel."))

    def answer(custom_id, params):
        schema = params["output_config"].get("format", {}).get("schema")
        return offline._answer(schema, "") if schema else f"Recap {custom_id}"

    batch = refusing("ch-1", answer=answer)

    def direct(**kwargs):
        return offline._answer(kwargs["schema"], None, "") if kwargs.get("schema") else "Recap"

    fake = FakeLLM(fallback=direct).install()
    url = f"/api/projects/{source}/beta-readers/run"
    assert client.post(url, json={"scope": "all"}).status_code == 201
    client.get(url)  # Takes over the recaps and submits the reactions
    job = client.get(url).json()
    assert [c.get("schema") is None for c in fake.calls[:2]] == [True, False]
    assert not [key for key in job["errors"] if key.startswith(("recap-", "1", "2"))]
    assert len(batch.batches) == 2
