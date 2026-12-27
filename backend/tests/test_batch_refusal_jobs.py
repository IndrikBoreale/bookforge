"""M32: the batch jobs with a table (translation, "Propose all", beta readers) ask a refused part
once more in the background and keep the finished ones."""

import json

import pytest

from app import batch_jobs
from app.beta_readers import store as beta_store
from app.beta_readers.models import PersonaCreate
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.errors import AppError
from app.jobs import sources
from app.llm import client as llm
from app.llm import fake as offline
from app.projects.db import connect
from app.variants import idle
from tests.helpers.autofix import chapter as written_chapter
from tests.helpers.autofix import edit, finding, review
from tests.helpers.batch_refusal import TEXTS, answering, refusing, set_budget
from tests.helpers.llm import FakeBatch, FakeLLM
from tests.helpers.threads import hold, run_inline


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    run_inline(monkeypatch)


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


def followed(client, url) -> dict:
    """The job once it has ended, polled as a page does."""
    for _ in range(10):
        if (job := client.get(url).json())["status"] != "in_progress":
            return job
    raise AssertionError("never ended")


def translate(client, target) -> dict:
    url = f"/api/projects/{target}/translation"
    client.post(f"{url}/start")
    return followed(client, f"{url}/job")


def late(slug, table) -> None:
    """The job was claimed so long ago that another poll may take it over."""
    with connect(slug) as conn:
        conn.execute(
            f"UPDATE {table} SET claimed_at = '2026-01-01T00:00:00+00:00'"
            " WHERE claimed_at IS NOT NULL"
        )


def test_a_repeat_that_takes_long_stores_a_translation_once(client, translation, monkeypatch):
    _source, target = translation
    refusing("ch-2", answer=translations)
    url = f"/api/projects/{target}/translation"

    def slow(**kwargs):
        late(target, "translation_jobs")
        client.get(f"{url}/job")
        return json.dumps({"title": "", "text": "Asked directly."})

    fake = FakeLLM(fallback=slow).install()
    client.post(f"{url}/start")
    store_chapter, stored = chapters.add_version, []

    def polled_meanwhile(slug, number, *args):
        stored.append(number)
        if len(stored) == 1:
            client.get(f"{url}/job")
        return store_chapter(slug, number, *args)

    monkeypatch.setattr(chapters, "add_version", polled_meanwhile)
    followed(client, f"{url}/job")
    assert stored == [1, 2]
    assert len(fake.calls) == 1


def test_a_claim_is_only_released_by_its_owner(client, translation):
    _source, target = translation
    FakeBatch(pending=9).install()
    client.post(f"/api/projects/{target}/translation/start")
    first = batch_jobs.claim(target, "translation_jobs", 1)
    late(target, "translation_jobs")
    second = batch_jobs.claim(target, "translation_jobs", 1)
    assert first and second
    batch_jobs.release(target, "translation_jobs", 1, first)
    assert not batch_jobs.claim(target, "translation_jobs", 1)
    batch_jobs.release(target, "translation_jobs", 1, second)
    assert batch_jobs.claim(target, "translation_jobs", 1)


def test_updating_a_variant_waits_for_repeats_and_makes_none(client, translation, monkeypatch):
    _source, target = translation
    refusing("ch-2", answer=translations)
    fake = answering()
    client.post(f"/api/projects/{target}/translation/start")
    running = hold(monkeypatch)
    sources._advanced.clear()
    with pytest.raises(AppError) as caught:
        idle.require_idle(target)
    assert caught.value.detail["code"] == "variants.job_running"
    assert len(running) == 1 and fake.calls == []
    running.pop()()
    assert len(fake.calls) == 1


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
    client.post(f"/api/projects/{target}/translation/start")
    client.get(f"/api/projects/{target}/translation/job")
    client.patch(f"/api/projects/{source}", json={"title": "Die neue Küste"})
    job = client.get(f"/api/projects/{target}/translation/job").json()
    assert job["errors"] == {"book": "llm.refused"} and fake.calls == []


def test_translation_over_budget_fails_with_a_text_without_numbers(client, translation):
    _source, target = translation
    refusing("ch-2", answer=translations)
    fake = answering()
    client.post(f"/api/projects/{target}/translation/start")
    set_budget(client, target, 0.0)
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
    job = followed(client, f"{base}/job")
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
    job = followed(client, url)
    assert [c.get("schema") is None for c in fake.calls[:2]] == [True, False]
    assert not [key for key in job["errors"] if key.startswith(("recap-", "1", "2"))]
    assert len(batch.batches) == 2


def test_a_beta_reading_with_a_long_repeat_is_sent_and_paid_once(client, translation):
    source, _target = translation
    beta_store.create_persona(source, PersonaCreate(name="Lena", portrait="Liest viel."))
    url = f"/api/projects/{source}/beta-readers/run"
    batch = refusing("ch-1")

    def submit(requests):
        batch_id = batch.submit(requests)
        if len(batch.batches) == 2:  # The reactions
            client.get(url)
        return batch_id

    llm.set_batch(submit, batch.poll)

    def slow(**kwargs):
        if kwargs.get("schema"):
            return offline._answer(kwargs["schema"], None, "")
        late(source, "beta_jobs")
        client.get(url)
        return "Recap"

    FakeLLM(fallback=slow).install()
    client.post(url, json={"scope": "all"})
    followed(client, url)
    assert len(batch.batches) == 2  # Recaps and reactions
