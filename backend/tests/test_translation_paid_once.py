"""No chapter is translated for money twice: neither one that is approved already (#563), nor one
that another request is translating at this moment (#558)."""

import threading
from contextlib import contextmanager

import pytest

from app.chapters import store as chapters
from app.errors import AppError
from app.llm import client as llm
from app.translation import batch as translation_batch
from tests.helpers import lost_batch
from tests.helpers import overview as helper
from tests.helpers.lost_batch import poll, retranslate, start, texts

slug, translation, batch = helper.slug, helper.translation, lost_batch.batch

ANSWER = '{"title": "", "text": "Alone."}'


def sent(batch) -> list[str]:
    return [request["custom_id"] for request in batch.requests]


def overview(client, slug: str) -> dict:
    return client.get(f"/api/projects/{slug}/translation").json()


def estimate(client, slug: str):
    return client.get(f"/api/projects/{slug}/costs/estimate?action=translation")


# --- Approved chapters (#563) --------------------------------------------------------------


@pytest.fixture
def one_approved(client, translation, batch):
    """Both chapters are translated, the first one is approved."""
    poll(client, translation)
    chapters.mark_approved(translation, 1, "Summary")
    return batch


def test_an_approved_chapter_is_not_sent_again(client, translation, one_approved):
    assert overview(client, translation)["to_translate"] == [2]
    job = start(client, translation).json()
    assert (sent(one_approved), job["chapters"]) == (["ch-2", "book"], {"2": "pending"})
    poll(client, translation)
    assert (len(texts(translation)), len(texts(translation, 2))) == (1, 2)


def test_the_estimate_leaves_approved_chapters_out(client, translation, one_approved):
    one = estimate(client, translation).json()
    chapters.unlock_for_fix(translation, 1)
    both = estimate(client, translation).json()
    assert (one["calls"], both["calls"]) == (2, 3)  # With the book details
    assert one["cost_usd"] < both["cost_usd"]


def test_nothing_is_sent_if_every_chapter_is_approved(client, translation, one_approved):
    chapters.mark_approved(translation, 2, "Summary")
    found = overview(client, translation)
    assert (found["source_chapters"], found["to_translate"]) == ([1, 2], [])
    for response in (start(client, translation), estimate(client, translation)):
        assert response.status_code == 400
        assert response.json()["detail"]["code"] == "translation.nothing_to_translate"
    assert len(one_approved.batches) == 1


# --- Two requests at the same time (#558) --------------------------------------------------


@contextmanager
def meanwhile(request):
    """`request()` runs in a thread and waits for Claude inside the block; yields the answers."""
    asked, go_on, answers = threading.Event(), threading.Event(), []

    def wait() -> None:
        asked.set()
        assert go_on.wait(10)

    thread = threading.Thread(target=lambda: answers.append(request(wait)))
    thread.start()
    try:
        assert asked.wait(10)
        yield answers
    finally:
        go_on.set()
        thread.join(10)


def refused(response) -> bool:
    detail = response.json()["detail"]
    return (response.status_code, detail["code"]) == (409, "translation.job_running")


def slow_start(client, slug, batch):
    def request(wait):
        submit = batch.submit

        def submit_slowly(requests):
            wait()
            return submit(requests)

        llm.set_batch(submit_slowly, batch.poll)
        return start(client, slug)

    return request


def slow_retranslation(client, slug, number=1):
    def request(wait):
        def answer(**_kwargs):
            wait()
            return ANSWER

        llm.set_llm(answer)
        return retranslate(client, slug, number)

    return request


@pytest.fixture
def ended(client, translation, batch):
    poll(client, translation)
    return batch


def test_two_starts_at_the_same_time_send_one_batch(client, translation, ended):
    with meanwhile(slow_start(client, translation, ended)) as answers:
        assert refused(start(client, translation))
    assert answers[0].status_code == 200
    assert len(ended.batches) == 2  # The one of the fixture and one new one


def test_no_start_while_a_chapter_is_translated_on_its_own(client, translation, ended):
    with meanwhile(slow_retranslation(client, translation)) as answers:
        assert refused(start(client, translation))
    assert answers[0].status_code == 200
    assert len(ended.batches) == 1
    assert start(client, translation).status_code == 200


def test_no_single_chapter_while_a_batch_is_sent(client, translation, ended):
    llm.set_llm(lambda **_: ANSWER)
    with meanwhile(slow_start(client, translation, ended)):
        assert refused(retranslate(client, translation))
    assert refused(retranslate(client, translation))  # And while it runs
    assert len(texts(translation)) == 1


def test_no_single_chapter_if_a_start_ends_in_between(client, translation, ended, monkeypatch):
    """The start stores its job and lets go while the other request looks for both."""
    read, paying = translation_batch.running_job, translation_batch._paying
    paying.acquire(translation, "translation.job_running")

    def read_before_the_end(slug):
        job = read(slug)
        translation_batch.JOBS.insert(slug, batch_id="other", chapters={"1": "pending"})
        paying.release(slug)
        return job

    monkeypatch.setattr(translation_batch, "running_job", read_before_the_end)
    llm.set_llm(lambda **_: ANSWER)
    try:
        assert refused(retranslate(client, translation))
    finally:
        paying.release(translation)


def test_a_chapter_is_translated_once_at_a_time_and_others_beside_it(client, translation, ended):
    with meanwhile(slow_retranslation(client, translation, 1)) as answers:
        llm.set_llm(lambda **_: ANSWER)
        assert refused(retranslate(client, translation, 1))
        assert retranslate(client, translation, 2).status_code == 200
    assert answers[0].status_code == 200
    assert (len(texts(translation)), len(texts(translation, 2))) == (2, 2)


def test_a_failed_request_blocks_nothing(client, translation, ended):
    def broken(*_args, **_kwargs):
        raise AppError(502, "llm.connection_error")

    llm.set_llm(broken)
    assert retranslate(client, translation).status_code == 502
    llm.set_batch(broken, ended.poll)
    assert start(client, translation).status_code == 502
    llm.set_batch(ended.submit, ended.poll)
    assert start(client, translation).status_code == 200
