"""What the real batch poll makes of a batch the API does not show or has no results of any more
(https://platform.claude.com/docs/en/build-with-claude/batch-processing): only the API itself may
say that a batch is lost, as whoever asks then gives up what was paid."""

from datetime import UTC, datetime, timedelta

import anthropic
import httpx
import pytest

from app.db import connect
from app.errors import AppError
from app.llm import batch_calls
from app.llm import client as llm
from tests.helpers.claude_sdk import FakeSdk

NOT_FOUND = {"type": "error", "error": {"type": "not_found_error", "message": "Not found"}}


@pytest.fixture
def sdk(client, monkeypatch) -> FakeSdk:
    sdk = FakeSdk().install(monkeypatch)
    llm.batch_submit([llm.batch_request("ch-1", system="s", prompt="p")])
    return sdk


def failure() -> AppError:
    with pytest.raises(AppError) as raised:
        llm.batch_poll("msgbatch_1")
    return raised.value


def answer_404(sdk, body: object) -> None:
    def refuse(_batch_id):
        request = httpx.Request("GET", "https://api.anthropic.com")
        response = httpx.Response(404, request=request)
        raise anthropic.NotFoundError("not found", response=response, body=body)

    sdk.messages.batches.retrieve = refuse


def test_a_batch_the_api_does_not_know(sdk):
    answer_404(sdk, NOT_FOUND)
    error = failure()
    assert error.detail["code"] == "batch.unknown"
    assert batch_calls.is_lost(error)


@pytest.mark.parametrize("body", [None, "<html>404</html>", {"error": "no such page"}])
def test_a_404_of_something_else_is_no_lost_batch(sdk, body):
    """E.g. of a proxy between BookForge and the API."""
    answer_404(sdk, body)
    error = failure()
    assert error.detail == {"code": "llm.api_error", "params": {"status": 404}}
    assert not batch_calls.is_lost(error)


def without_results(sdk, **fields) -> None:
    retrieve = sdk.messages.batches.retrieve

    def ended(batch_id):
        batch = retrieve(batch_id)
        batch.results_url = None
        for name, value in fields.items():
            setattr(batch, name, value)
        return batch

    def none(_batch_id):
        raise anthropic.AnthropicError("No `results_url` for the given batch")

    sdk.messages.batches.retrieve, sdk.messages.batches.results = ended, none


@pytest.mark.parametrize(
    "fields",
    [
        {"archived_at": datetime.now(UTC)},
        {"created_at": datetime.now(UTC) - timedelta(days=30)},
    ],
)
def test_a_batch_whose_results_are_gone(sdk, fields):
    without_results(sdk, **fields)
    error = failure()
    assert error.detail["code"] == "batch.no_results"
    assert batch_calls.is_lost(error)


def test_results_that_are_not_there_yet(sdk):
    without_results(sdk, created_at=datetime.now(UTC) - timedelta(hours=1))
    assert llm.batch_poll("msgbatch_1")["status"] == "in_progress"


def test_a_connection_cut_while_the_results_are_read(sdk):
    """The SDK hands on the errors of its HTTP library then (#568)."""
    results = sdk.messages.batches.results

    def cut(batch_id):
        yield from results(batch_id)
        raise httpx.RemoteProtocolError("peer closed connection")

    sdk.messages.batches.results = cut
    error = failure()
    assert (error.status_code, error.detail["code"]) == (502, "llm.connection_error")
    assert usage_rows() == 0
    sdk.messages.batches.results = results
    assert llm.batch_poll("msgbatch_1")["results"]["ch-1"]["ok"]
    assert usage_rows() == 1


def usage_rows() -> int:
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM llm_usage").fetchone()[0]
