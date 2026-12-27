"""M32: each Batch API feature asks a refused part once more and keeps the finished ones."""

import json

import pytest

from app import batch_jobs
from app.beta_readers import store as beta_store
from app.beta_readers.models import PersonaCreate
from app.book import review_batch, review_chunks
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.craft import batch as craft_batch
from app.errors import AppError
from app.jobs import runner, sources
from app.llm import client as llm
from app.llm import fake as offline
from app.llm import profiles
from app.projects.db import connect
from app.variants import idle
from tests.helpers.autofix import chapter as written_chapter
from tests.helpers.autofix import edit, finding, review
from tests.helpers.llm import FakeBatch, FakeLLM
from tests.helpers.threads import hold, run_inline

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


def start(client, slug, name) -> dict:
    """Runs a server job; `name` is its path."""
    url = f"/api/projects/{slug}/{name}/job"
    body = {"json": {"continuity": True, "batch": True}} if name == "book/review" else {}
    client.post(url, **body)
    return client.get(url).json()


def run_review(client, slug):
    assert start(client, slug, "book/review")["status"] == "done"
    return client.get(f"/api/projects/{slug}/book/review").json()


def set_budget(client, slug, limit):
    client.put(f"/api/projects/{slug}/costs/budget", json={"limit_usd": limit})


def edit_chapter(client, slug, number, text="Alles neu."):
    client.put(f"/api/projects/{slug}/chapters/{number}/content", json={"content": text})


def logic_calls(fake: FakeLLM) -> list:
    return [c for c in fake.calls if "findings" in (c.get("schema") or {}).get("properties", {})]


@pytest.fixture
def in_parts(monkeypatch):
    monkeypatch.setattr(review_chunks, "needs_parts", lambda book, bible: True)
    monkeypatch.setattr(review_chunks, "PART_WORDS", 1)


def refuse(**kwargs):
    raise AppError(422, "llm.refused")


def test_whole_book_review(client, written):
    refusing("book-review")
    fake = answering()
    assert run_review(client, written)["continuity_error"] is None
    assert len(logic_calls(fake)) == 1


def test_a_refused_part_of_a_long_book_blocks_no_later_run(client, written, in_parts):
    """Each run asks for it once, and the finished parts are never paid for again."""
    batch = refusing("book-review-part-2")
    fake = FakeLLM(fallback=refuse).install()
    for calls in (1, 2):
        assert run_review(client, written)["continuity_error"]["code"] == "llm.refused"
        assert len(fake.calls) == calls and len(batch.batches) == 1
    answering()
    assert run_review(client, written)["continuity_error"] is None
    assert len(batch.batches) == 2  # The second one is the synthesis
    assert review_batch._pending.load(written, "_parts") is None


def test_a_failed_part_of_a_long_book_is_sent_again(client, written, in_parts):
    batch = FakeBatch().install()
    batch.results = {"book-review-part-1": {"ok": False, "error": "batch.expired"}}
    answering()
    assert run_review(client, written)["continuity_error"]["code"] == "batch.expired"
    batch.results = None
    assert run_review(client, written)["continuity_error"] is None


@pytest.mark.parametrize("long", [False, True])
def test_a_review_of_a_changed_book_is_not_asked_again(client, written, monkeypatch, long):
    if long:
        monkeypatch.setattr(review_chunks, "needs_parts", lambda book, bible: True)
        monkeypatch.setattr(review_chunks, "PART_WORDS", 1)
    refusing("book-review", "book-review-part-2", pending=1)
    fake = answering()
    monkeypatch.setattr("time.sleep", lambda _seconds: edit_chapter(client, written, 2))
    assert run_review(client, written)["continuity_error"]["code"] == "llm.refused"
    assert fake.calls == []


def test_a_kept_batch_of_another_model_is_not_used(client, written, monkeypatch):
    batch = refusing("book-review")
    FakeLLM(fallback=refuse).install()
    run_review(client, written)
    monkeypatch.setitem(profiles.PROFILES, "book_review", profiles.Profile("analysis", "low"))
    run_review(client, written)
    assert len(batch.batches) == 2


def test_a_review_stopped_before_its_report_keeps_the_batch(client, written, monkeypatch):
    batch = FakeBatch().install()
    url = f"/api/projects/{written}/book/review/job"

    def stopped(slug, text):
        client.post(f"{url}/cancel")
        return [], "ok"

    with monkeypatch.context() as patch:
        patch.setattr("app.checks.runner.check_text", stopped)
        assert start(client, written, "book/review")["status"] == "cancelled"
    assert run_review(client, written)["continuity_error"] is None
    assert len(batch.batches) == 1
    assert review_batch._pending.load(written) is None


@pytest.mark.parametrize("name", ["craft", "content-notes"])
def test_a_stop_during_a_repeat_keeps_the_paid_batch(client, written, name):
    edit_chapter(client, written, 1, TEXTS[1] + " Neu.")
    client.post(f"/api/projects/{written}/chapters", json={"brief": "Kapitel 3"})
    edit_chapter(client, written, 3, "Der dritte Text.")
    batch = refusing("ch-1", "ch-2")

    def stop_meanwhile(**kwargs):
        client.post(f"/api/projects/{written}/{name}/job/cancel")
        return offline._answer(kwargs["schema"], None, "")

    first = FakeLLM(fallback=stop_meanwhile).install()
    assert start(client, written, name)["status"] == "cancelled"
    assert len(first.calls) == 1  # Noticed before the second repeat
    second = answering()
    job = start(client, written, name)
    assert (job["status"], job["done"], job["total"]) == ("done", 3, 3)
    assert len(second.calls) == 1 and len(batch.batches) == 1


@pytest.mark.parametrize("name", ["craft", "content-notes"])
def test_after_a_budget_stop_the_next_run_asks_directly(client, written, name):
    batch = refusing("ch-2", pending=1)
    fake = answering()
    url = f"/api/projects/{written}/{name}/job"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("time.sleep", lambda _seconds: set_budget(client, written, 0.0))
        client.post(url)
    assert client.get(url).json()["done"] == 1 and fake.calls == []
    set_budget(client, written, 100)
    client.post(url)
    assert client.get(url).json()["done"] == 1
    assert len(fake.calls) == 1 and len(batch.batches) == 1
    assert review_batch._pending.load(written, craft_batch.PHASE) is None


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
