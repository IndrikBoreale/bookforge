"""Craft reviews of all chapters over the Batch API (craft/batch.py, server job)."""

import pytest

from app.book import review_batch
from app.costs import pricing
from app.craft import batch as craft_batch
from app.jobs import runner
from tests.helpers.llm import FakeBatch
from tests.helpers.threads import run_inline

TEXTS = {
    1: "Mara stieg zum Leuchtturm. Sie sah das Licht.\n\n* * *\n\nJonas wartete am Steg.",
    2: "„Hallo“, sagte Mara. „Hallo“, sagte Jonas.\n\nDann gingen sie zum Hafen.",
}


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    run_inline(monkeypatch)
    monkeypatch.setattr(review_batch, "POLL_SECONDS", 0)
    runner._jobs.clear()
    yield
    runner._jobs.clear()


@pytest.fixture
def book(client, project):
    slug = project["slug"]
    for number, text in TEXTS.items():
        client.post(f"/api/projects/{slug}/chapters", json={"brief": f"Kapitel {number}"})
        client.put(f"/api/projects/{slug}/chapters/{number}/content", json={"content": text})
    # A planned chapter without text is never sent
    client.post(f"/api/projects/{slug}/chapters", json={"brief": "Noch leer"})
    return slug


def _review(custom_id, params):
    return {
        "summary": f"Urteil zu {custom_id}",
        "scenes": [
            {
                "index": 1,
                "tension": 14,
                "pacing": "slow",
                "goal": "Licht",
                "conflict": "Wind",
                "outcome": "Steg",
                "note": "",
            }
        ],
        "findings": [
            {
                "category": "show_tell",
                "severity": "low",
                "quote": "Sie sah das Licht.",
                "comment": "Filterwort",
                "suggestion": "Das Licht flackerte.",
            }
        ],
    }


def _start(client, slug):
    return client.post(f"/api/projects/{slug}/craft/job")


def test_one_request_per_chapter_and_a_review_stored_for_each(client, book):
    batch = FakeBatch(_review, pending=1).install()
    response = _start(client, book)
    assert response.status_code == 200, response.text
    job = client.get(f"/api/projects/{book}/craft/job").json()
    assert job["status"] == "done" and job["done"] == job["total"] == 2
    assert [r["custom_id"] for r in batch.requests] == ["ch-1", "ch-2"]
    assert all(r["params"]["max_tokens"] == craft_batch.MAX_TOKENS for r in batch.requests)
    for number in TEXTS:
        data = client.get(f"/api/projects/{book}/chapters/{number}/craft").json()
        assert data["review"]["summary"] == f"Urteil zu ch-{number}"
        assert data["review_stale"] is False
        assert data["review"]["scenes"][0]["tension"] == 10
    first = client.get(f"/api/projects/{book}/chapters/1/craft").json()["review"]
    assert first["findings"][0]["offset"] is not None
    assert review_batch._pending.load(book, craft_batch.PHASE) is None
    # Everything is current now: nothing left to review
    again = _start(client, book)
    assert again.status_code == 400
    assert again.json()["detail"]["code"] == "craft.nothing_to_review"


def test_current_review_is_skipped_and_stale_one_redone(client, book):
    FakeBatch(_review).install()
    assert _start(client, book).status_code == 200
    client.put(f"/api/projects/{book}/chapters/2/content", json={"content": "Neu geschrieben."})
    assert craft_batch.todo(book) == [2]
    batch = FakeBatch(_review).install()
    assert _start(client, book).status_code == 200
    assert [r["custom_id"] for r in batch.requests] == ["ch-2"]


def test_a_failed_result_does_not_stop_the_others(client, book):
    batch = FakeBatch(_review).install()
    batch.fail = {"ch-1"}
    assert _start(client, book).status_code == 200
    job = client.get(f"/api/projects/{book}/craft/job").json()
    assert job["status"] == "done" and (job["done"], job["total"]) == (1, 2)
    assert client.get(f"/api/projects/{book}/chapters/1/craft").json()["review"] is None
    assert client.get(f"/api/projects/{book}/chapters/2/craft").json()["review"] is not None
    assert craft_batch.todo(book) == [1]


def test_chapter_changed_while_the_batch_ran_is_not_stored(client, book):
    def answer(custom_id, params):
        if custom_id == "ch-1":
            client.put(f"/api/projects/{book}/chapters/1/content", json={"content": "Anders."})
        return _review(custom_id, params)

    FakeBatch(answer).install()
    assert _start(client, book).status_code == 200
    assert client.get(f"/api/projects/{book}/chapters/1/craft").json()["review"] is None
    assert client.get(f"/api/projects/{book}/chapters/2/craft").json()["review"] is not None


def test_estimate_is_batch_at_half_the_price(client, book):
    estimate = client.get(
        f"/api/projects/{book}/costs/estimate", params={"action": "craft_batch"}
    ).json()
    assert estimate["batch"] is True and estimate["calls"] == 2
    direct = pricing.cost_usd(
        estimate["model"],
        input_tokens=estimate["input_tokens"],
        output_tokens=estimate["output_tokens"],
    )
    assert estimate["cost_usd"] == pytest.approx(direct / 2, abs=1e-5)  # each call is rounded


def test_job_is_listed(client, book):
    FakeBatch(_review).install()
    _start(client, book)
    jobs = client.get("/api/jobs").json()["jobs"]
    job = next(j for j in jobs if j["kind"] == "craft_reviews")
    assert job["status"] == "done" and job["total"] == 2
    assert job["link"] == f"/projects/{book}/book"
