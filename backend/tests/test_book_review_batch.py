"""Book review over the Batch API (book/review_batch.py) and estimates with cache reads."""

import os
from datetime import UTC, datetime, timedelta

import pytest

from app.book import review, review_batch
from app.costs import estimate, tracker
from app.costs.tracker import CallInfo, UsageContext
from app.errors import AppError
from app.jobs import runner
from app.llm import client as llm
from tests.helpers.chapters import draft
from tests.helpers.llm import FakeBatch
from tests.helpers.threads import run_inline
from tests.workflow import accept


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    run_inline(monkeypatch)
    monkeypatch.setattr(review_batch, "POLL_SECONDS", 0)
    runner._jobs.clear()
    yield
    runner._jobs.clear()


@pytest.fixture
def written(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Eins", "brief": "Abend"})
    draft(client, book, 1)
    accept(client, book, 1)
    return book


def _findings(custom_id, params):
    return {"findings": []}


def test_batch_review_waits_for_the_batch_and_stores_the_report(client, written, claude):
    batch = FakeBatch(_findings, pending=2).install()
    claude.calls.clear()
    response = client.post(
        f"/api/projects/{written}/book/review/job", json={"continuity": True, "batch": True}
    )
    assert response.status_code == 200, response.text
    job = client.get(f"/api/projects/{written}/book/review/job").json()
    assert job["status"] == "done"
    assert [r["custom_id"] for r in batch.requests] == ["book-review"]
    assert "betas" not in batch.requests[0]["params"]
    assert batch.polls == 3
    # No direct call: the logic check went over the Batch API only
    assert not [c for c in claude.calls if "findings" in str(c.get("schema"))]
    report = client.get(f"/api/projects/{written}/book/review").json()
    assert report["continuity"] == [] and report["continuity_error"] is None
    assert review_batch._pending.load(written) is None


def test_cancelled_batch_is_picked_up_by_the_next_run_of_the_same_text(written):
    batch = FakeBatch(_findings, status="in_progress").install()

    class Stop(Exception):
        pass

    def stop():
        raise Stop

    def ask(prompt="Buch"):
        waiting = review_batch.waiting(lambda phase, done: stop(), lambda custom_id: True)
        request = {"system": "s", "prompt": prompt, "schema": {}, "max_tokens": 10}
        return review_batch.findings(written, dict, waiting, **request)

    with pytest.raises(Stop):
        ask()
    assert review_batch._pending.load(written).batch_id == "batch-1"
    batch.status = "ended"
    for _ in range(2):  # Also as long as nobody said the answer is stored
        assert ask() == {"findings": []}
    assert len(batch.batches) == 1
    # A changed text is a new request, and so is the same one after its answer was stored
    ask("Neu")
    review_batch.done(written)
    ask("Neu")
    assert len(batch.batches) == 3


def test_a_batch_from_before_the_requests_were_remembered_is_still_used(written):
    batch = FakeBatch(_findings).install()
    request = {"system": "s", "prompt": "Buch", "schema": {}, "max_tokens": 10}
    waiting = review_batch.waiting(lambda phase, done: None, lambda custom_id: True)
    review_batch.findings(written, dict, waiting, **request)
    with tracker.connect() as conn:
        conn.execute("UPDATE llm_batch_calls SET request_hash = NULL")
    review_batch.findings(written, dict, waiting, **request)
    assert len(batch.batches) == 1


@pytest.fixture
def kept(written):
    """A batch whose answer nobody has stored, and what goes on with it."""
    batch = FakeBatch(_findings).install()
    waiting = review_batch.waiting(lambda phase, done: None, lambda custom_id: True)
    request = {"system": "s", "prompt": "Buch", "schema": {}, "max_tokens": 10}

    def ask():
        return review_batch.findings(written, dict, waiting, **request)

    ask()
    return batch, ask


def test_an_old_batch_is_still_asked_before_a_new_one_is_paid(written, kept):
    batch, ask = kept
    pending = review_batch._pending.load(written)
    pending.submitted_at = datetime.now(UTC) - timedelta(days=29)
    review_batch._pending.save(written, "", pending)
    assert ask() == {"findings": []}
    assert len(batch.batches) == 1


def test_the_time_of_the_file_does_not_make_a_batch_older(written, kept):
    batch, ask = kept
    os.utime(review_batch._pending.path(written), times=(0, 0))
    ask()
    assert len(batch.batches) == 1


@pytest.mark.parametrize("code", ["batch.unknown", "batch.no_results"])
def test_a_batch_the_api_does_not_have_is_sent_again_once(written, kept, code):
    """E.g. the project came from another computer with another API key."""
    batch, ask = kept
    poll, unknown = batch.poll, {"batch-1"}

    def polled(batch_id):
        if batch_id in unknown:
            raise AppError(400, code)
        return poll(batch_id)

    llm.set_batch(batch.submit, polled)
    assert ask() == {"findings": []}
    assert review_batch._pending.load(written).batch_id == "batch-2"
    unknown |= {"batch-2", "batch-3"}
    with pytest.raises(AppError):
        ask()
    assert len(batch.batches) == 3


def test_a_404_that_is_not_the_apis_own_pays_for_no_new_batch(written, kept):
    batch, ask = kept

    def polled(_batch_id):
        raise AppError(502, "llm.api_error", status=404)

    llm.set_batch(batch.submit, polled)
    with pytest.raises(AppError):
        ask()
    assert len(batch.batches) == 1
    llm.set_batch(batch.submit, batch.poll)
    assert ask() == {"findings": []}
    assert len(batch.batches) == 1


def test_a_cancelled_review_stops_at_once_and_is_no_error(written, caplog):
    FakeBatch(_findings, status="in_progress").install()
    steps = []

    def progress(phase: str, done: int) -> None:
        steps.append(phase)
        if len(steps) == 2:  # while the batch is waited for
            raise runner.Cancelled

    with pytest.raises(runner.Cancelled):
        review.run_review(written, progress=progress, batch=True)
    assert steps == ["continuity"] * 2
    assert [r for r in caplog.records if r.name == "app.book.review"] == []


def test_batch_review_estimate_is_half_the_price(client, written):
    url = f"/api/projects/{written}/costs/estimate"
    direct = client.get(url, params={"action": "review"}).json()
    batch = client.get(url, params={"action": "review_batch"}).json()
    assert batch["batch"] is True
    assert batch["input_tokens"] == direct["input_tokens"]
    assert batch["cost_usd"] == pytest.approx(direct["cost_usd"] / 2)


def _record(slug: str, action: str, chapter: int, ago: timedelta) -> None:
    tracker.record(
        "claude-opus-5-5",
        {"input_tokens": 1, "output_tokens": 1},
        ctx=UsageContext(project=slug, chapter=chapter, action=action),
        info=CallInfo(profile="draft"),
    )
    at = (datetime.now(UTC) - ago).isoformat()
    with tracker.connect() as conn:
        conn.execute("UPDATE llm_usage SET created_at = ? WHERE project = ?", (at, slug))


def _rewrite_cost(slug: str) -> float:
    return estimate.estimate(slug, "rewrite", 1).cost_usd


def test_rewrite_estimate_counts_cache_reads_only_while_the_entries_live(written):
    with tracker.connect() as conn:
        conn.execute("DELETE FROM llm_usage")
    cold = _rewrite_cost(written)
    _record(written, "draft", 1, timedelta(hours=2))
    assert _rewrite_cost(written) == pytest.approx(cold)
    _record(written, "draft", 1, timedelta(minutes=30))
    book_block = _rewrite_cost(written)  # the stable book block lives for an hour
    assert book_block < cold
    _record(written, "draft", 1, timedelta(minutes=1))
    assert _rewrite_cost(written) < book_block  # the chapter context too, for 5 minutes
