"""M32: the server jobs that wait for a batch (whole-book review, craft reviews, content notes) ask
a refused part once more and keep the batch until its results are stored."""

import pytest

from app.book import review_batch, review_chunks
from app.craft import batch as craft_batch
from app.db import connect as global_db
from app.jobs import runner
from app.llm import fake as offline
from app.llm import profiles
from tests.helpers.batch_refusal import TEXTS, answering, refuse, refusing, set_budget
from tests.helpers.llm import FakeBatch, FakeLLM
from tests.helpers.threads import run_inline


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


def start(client, slug, name) -> dict:
    """Runs a server job; `name` is its path."""
    url = f"/api/projects/{slug}/{name}/job"
    body = {"json": {"continuity": True, "batch": True}} if name == "book/review" else {}
    client.post(url, **body)
    return client.get(url).json()


def run_review(client, slug):
    assert start(client, slug, "book/review")["status"] == "done"
    return client.get(f"/api/projects/{slug}/book/review").json()


def edit_chapter(client, slug, number, text="Alles neu."):
    client.put(f"/api/projects/{slug}/chapters/{number}/content", json={"content": text})


def logic_calls(fake: FakeLLM) -> list:
    return [c for c in fake.calls if "findings" in (c.get("schema") or {}).get("properties", {})]


@pytest.fixture
def in_parts(monkeypatch):
    monkeypatch.setattr(review_chunks, "needs_parts", lambda book, bible: True)
    monkeypatch.setattr(review_chunks, "PART_WORDS", 1)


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


@pytest.mark.parametrize("name", ["book/review", "craft", "content-notes"])
def test_a_refused_batch_nobody_remembers_is_not_kept(client, written, name):
    """Its part could never be asked directly, so every later run would end the same way."""
    batch = refusing("book-review", "ch-1", "ch-2")
    fake = FakeLLM(fallback=refuse).install()
    start(client, written, name)
    asked = len(fake.calls)
    with global_db() as conn:
        conn.execute("DELETE FROM llm_batch_calls")
    start(client, written, name)
    assert len(fake.calls) == asked and len(batch.batches) == 1
    start(client, written, name)
    assert len(fake.calls) == 2 * asked and len(batch.batches) == 2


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
