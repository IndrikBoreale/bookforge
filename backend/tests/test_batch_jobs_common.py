"""What every job on the Batch API must do, whichever feature owns it: end once the API no longer
has its batch, start again without paying twice, keep running through errors that pass, and never
pay twice for two starts at the same time. Every user of `llm.batch_poll`
belongs into `FEATURES`."""

import re
import threading
from pathlib import Path

import pytest

from app.errors import AppError
from tests.helpers import batch_features
from tests.helpers.batch_features import FEATURES, Feature

APP = Path(__file__).parents[1] / "app"
# The review keeps its batch in a file and waits for it in a server job (test_book_review_batch.py)
OWN_WAY = {"book/review_batch.py"}
LOST = ["batch.unknown", "batch.no_results"]
feature = batch_features.feature


def test_every_user_of_the_batch_api_is_tested_here():
    call = re.compile(r"\bllm\.batch_poll\(")
    users = {
        path.relative_to(APP).as_posix()
        for path in APP.rglob("*.py")
        if call.search(path.read_text("utf-8"))
    }
    assert users == {made.module for made in FEATURES} | OWN_WAY, "Add the feature to FEATURES"


@pytest.mark.parametrize("code", LOST)
def test_a_lost_batch_ends_the_job_and_a_new_one_can_start(feature: Feature, code):
    assert feature.start().is_success
    feature.batch.error = AppError(400, code)
    job = feature.poll()
    assert job["status"] == "failed" and job["finished_at"]
    assert feature.poll()["status"] == "failed"
    assert feature.start().is_success
    assert feature.latest()["status"] == "in_progress"
    assert len(feature.batch.batches) == 2


def test_starting_again_goes_on_with_a_batch_the_api_shows_again(feature: Feature):
    feature.start()
    feature.batch.error = AppError(400, "batch.unknown")
    feature.poll()
    feature.batch.error = None
    assert feature.start().is_success
    job = feature.latest()
    assert job["status"] == "in_progress" and not job["finished_at"]
    assert len(feature.batch.batches) == 1  # Nothing is paid again
    assert feature.poll()["status"] == "ended"


@pytest.mark.parametrize("code", ["llm.connection_error", "llm.no_api_key", "llm.overloaded"])
def test_an_error_that_can_pass_gives_nothing_up(feature: Feature, code):
    feature.start()
    feature.batch.error = AppError(502, code)
    assert feature.poll_raw().status_code == 502
    assert feature.latest()["status"] == "in_progress"

    feature.batch.error = AppError(400, "batch.unknown")
    feature.poll()
    feature.batch.error = AppError(502, code)
    assert feature.start().status_code == 502  # Whether the first batch is lost is not clear
    assert (len(feature.batch.batches), feature.latest()["status"]) == (1, "failed")


def test_two_starts_at_the_same_time_pay_once(feature: Feature):
    second = []
    submit = feature.batch.submit

    def slowly(requests):
        if not second:  # The other tab, while the first request is on its way to Claude
            second.append(None)
            thread = threading.Thread(target=lambda: second.append(feature.start()))
            thread.start()
            thread.join(20)
        return submit(requests)

    feature.batch.use(slowly)
    assert feature.start().is_success
    assert second[1].status_code == 409
    assert second[1].json()["detail"]["code"].endswith(".job_running")
    assert len(feature.batch.batches) == 1


def test_a_stop_while_a_lost_job_goes_on_again_loses_no_proposal(client, project, monkeypatch):
    """The job runs and its findings wait again, or neither."""
    from app.autofix import queue

    autofix = batch_features._autofix(client, project["slug"], batch_features.LostBatch().install())
    autofix.start()
    autofix.batch.error = AppError(400, "batch.unknown")
    autofix.poll()
    autofix.batch.error = None

    def stop(conn, *_args):
        wait_again(conn, *_args)
        raise KeyboardInterrupt

    wait_again = queue.store.wait_again
    with monkeypatch.context() as patch:
        patch.setattr(queue.store, "wait_again", stop)
        with pytest.raises(KeyboardInterrupt):
            queue.propose_all(project["slug"])
    assert autofix.latest()["status"] == "failed"
    autofix.start()
    assert "failed" not in autofix.latest()["states"].values()
    assert len(autofix.batch.batches) == 1


def test_an_edited_reader_is_asked_anew(client, project, monkeypatch):
    """What the old batch says comes from the reader as they were."""
    batch_features.run_inline(monkeypatch)
    beta = batch_features._beta(client, project["slug"], batch_features.LostBatch().install())
    beta.start()
    beta.batch.error = AppError(400, "batch.unknown")
    beta.poll()
    beta.batch.error = None
    base = f"/api/projects/{project['slug']}/beta-readers/personas"
    reader = client.get(base).json()[0]
    assert client.put(f"{base}/{reader['id']}", json={"portrait": "Reads slowly."}).is_success
    beta.start()
    assert len(beta.batch.batches) == 2
