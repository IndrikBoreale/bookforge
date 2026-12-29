"""M32: a refused part of a batch is asked once more as a direct call (llm/batch_repeat.py)."""

import json

import pytest

from app.costs import tracker
from app.costs.tracker import UsageContext, usage_context
from app.db import connect
from app.errors import AppError
from app.llm import batch_calls
from app.llm import client as llm
from app.llm.batch_repeat import MAX_TRIES
from tests.helpers.claude_sdk import FakeSdk
from tests.helpers.llm import FakeBatch, FakeLLM
from tests.helpers.threads import hold, run_inline

REFUSED = {"ok": False, "error": "llm.refused"}
SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}}}


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    run_inline(monkeypatch)


def request(custom_id: str, prompt: str = "Seite", **changes) -> dict:
    call = {"effort": "low", "profile": "craft"} | changes
    return llm.batch_request(custom_id, system="s", prompt=f"{prompt} {custom_id}", **call)


def submit(*custom_ids: str, fail: tuple[str, ...] = ("ch-2",), **changes) -> str:
    batch = FakeBatch(lambda custom_id, params: f"batch {custom_id}").install()
    batch.fail = set(fail)
    return llm.batch_submit([request(c, **changes) for c in custom_ids])


def direct(answer="direct") -> FakeLLM:
    return FakeLLM({"Seite": answer}, strict=True).install()


def failing(code: str, status: int = 502):
    def fail(call):
        raise AppError(status, code)

    return fail


def poll(batch_id: str, rebuild=request, **kwargs) -> dict:
    return llm.batch_poll(batch_id, rebuild, **kwargs)


def results(batch_id: str, rebuild=request) -> dict:
    """Polls until the batch has ended, as a page does."""
    for _ in range(10):
        info = poll(batch_id, rebuild)
        if info["status"] == "ended":
            return info["results"]
    raise AssertionError("never ended")


def usage_rows() -> list[dict]:
    with connect() as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM llm_usage ORDER BY id")]


def test_only_the_refused_part_is_asked_once_more_and_its_answer_is_kept():
    batch_id = submit("ch-1", "ch-2")
    fake = direct()
    for _ in range(3):  # Later polls, also of a restarted app, hand out the same answer
        found = results(batch_id)
        assert found["ch-1"] == {"ok": True, "text": "batch ch-1"}
        assert found["ch-2"] == {"ok": True, "text": "direct"}
    [call] = fake.calls
    assert call["prompt"] == "Seite ch-2" and call["effort"] == "low"


def test_a_poll_answers_at_once_while_the_repeat_runs(monkeypatch):
    batch = FakeBatch(lambda custom_id, params: f"batch {custom_id}").install()
    batch.fail = {"ch-2"}
    batch_id = llm.batch_submit([request("ch-1"), request("ch-2")])
    fake = direct()
    running = hold(monkeypatch)
    for _ in range(2):
        info = poll(batch_id)
        assert info["status"] == "in_progress" and "results" not in info
        assert info["counts"] == {"succeeded": 1, "repeating": 1}
    assert len(running) == 1 and fake.calls == []
    assert batch.polls == 1  # The results are not fetched again meanwhile
    running.pop()()
    assert results(batch_id)["ch-2"]["text"] == "direct"
    assert running == [] and len(fake.calls) == 1


@pytest.mark.parametrize("code", ["llm.refused", "llm.too_long"])
def test_a_failed_repeat_leaves_the_part_refused_for_good(code):
    batch_id = submit("ch-2")
    fake = direct(failing(code))
    assert results(batch_id)["ch-2"] == REFUSED
    assert results(batch_id)["ch-2"] == REFUSED
    assert len(fake.calls) == 1


@pytest.mark.parametrize("code", ["llm.rate_limited", "llm.overloaded", "llm.connection_error"])
def test_a_passing_error_does_not_use_up_the_one_try(code):
    batch_id = submit("ch-2")
    direct(failing(code))
    assert poll(batch_id)["status"] == "in_progress"
    direct()
    assert results(batch_id)["ch-2"]["text"] == "direct"


def test_a_lasting_error_ends_after_a_few_tries():
    batch_id = submit("ch-2")
    fake = direct(failing("llm.overloaded"))
    assert results(batch_id)["ch-2"] == REFUSED
    assert len(fake.calls) == MAX_TRIES


def test_an_answer_that_is_no_json_is_not_stored():
    batch_id = submit("ch-2", schema=SCHEMA)
    fake = FakeLLM(fallback=lambda **kwargs: '{"text": "halb{"text": "ganz"}').install()
    assert results(batch_id, lambda c: request(c, schema=SCHEMA))["ch-2"] == REFUSED
    assert len(fake.calls) == 1


def test_a_repeat_cut_off_by_a_restart_is_not_started_again():
    batch_id = submit("ch-2")

    class Killed(BaseException):
        pass

    def die(call):
        raise Killed

    direct(die)
    with pytest.raises(Killed):
        poll(batch_id)
    fake = direct()
    assert results(batch_id)["ch-2"] == REFUSED
    assert fake.calls == []


def test_a_job_that_waits_is_asked_before_each_repeat():
    """A server job runs the repeats itself and can be stopped between them."""
    batch_id = submit("ch-1", "ch-2", fail=("ch-1", "ch-2"))
    fake = direct()

    class Stop(Exception):
        pass

    def asking():
        if fake.calls:
            raise Stop

    with pytest.raises(Stop):
        poll(batch_id, asking=asking)
    assert [c["prompt"] for c in fake.calls] == ["Seite ch-1"]
    found = poll(batch_id, asking=lambda: None)["results"]  # In the same poll
    assert {r["text"] for r in found.values()} == {"direct"}
    assert [c["prompt"] for c in fake.calls] == ["Seite ch-1", "Seite ch-2"]


def test_a_changed_request_is_not_asked_with_another_text():
    batch_id = submit("ch-2")
    fake = direct()
    assert results(batch_id, lambda c: request(c, "Neue Seite"))["ch-2"] == REFUSED
    assert results(batch_id, lambda c: None)["ch-2"] == REFUSED
    assert fake.calls == []


@pytest.mark.parametrize("error", ["batch.errored", "batch.expired", "llm.too_long"])
def test_other_failures_are_not_repeated(error):
    batch = FakeBatch().install()
    batch.results = {"ch-2": {"ok": False, "error": error}}
    batch_id = llm.batch_submit([request("ch-2")])
    fake = direct()
    assert results(batch_id)["ch-2"] == {"ok": False, "error": error}
    assert fake.calls == []


def test_nothing_is_repeated_without_a_way_to_rebuild_or_a_remembered_request():
    batch_id = submit("ch-2")
    fake = direct()
    assert llm.batch_poll(batch_id)["results"]["ch-2"] == REFUSED
    with connect() as conn:
        conn.execute("DELETE FROM llm_batch_calls")
    assert results(batch_id)["ch-2"] == REFUSED
    assert fake.calls == []


def test_the_budget_is_checked_first_and_a_later_poll_may_still_ask(project):
    slug = project["slug"]
    batch_id = submit("ch-1", "ch-2")
    tracker.record(
        "claude-opus-5-5",
        {"input_tokens": 100_000, "output_tokens": 1},
        ctx=UsageContext(project=slug),
    )
    tracker.set_budget(slug, 0.01)
    fake = direct()
    with usage_context(project=slug):
        found = poll(batch_id)["results"]
    assert found["ch-1"]["ok"]
    assert found["ch-2"]["error"] == "costs.budget_exceeded"
    assert found["ch-2"]["params"]["limit"] == 0.01
    assert fake.calls == []
    tracker.set_budget(slug, 100)
    with usage_context(project=slug):
        assert results(batch_id)["ch-2"]["text"] == "direct"


def test_a_model_without_a_fallback_repeats_on_the_next_stronger_one():
    haiku, sonnet = "claude-haiku-5-5", "claude-sonnet-5-5"
    for model, asked in ((haiku, sonnet), ("claude-haiku-5-5-20261101", sonnet), (sonnet, sonnet)):
        call = {"profile": "content_notes", "model": model}
        batch_id = submit("ch-2", **call)
        fake = direct()
        assert results(batch_id, lambda c, call=call: request(c, **call))["ch-2"]["ok"]
        assert [c["model"] for c in fake.calls] == [asked]
        batch_calls.forget_answers(batch_id)
        with connect() as conn:  # The fake counts its batches anew
            conn.execute("DELETE FROM llm_batch_calls")


def test_the_repeat_has_the_fallback_and_is_booked_at_the_normal_price(project, monkeypatch):
    def answer(params):
        return ("Text", "end_turn") if "fallbacks" in params else ("", "refusal")

    sdk = FakeSdk(answer).install(monkeypatch)
    slug = project["slug"]
    with usage_context(project=slug, action="craft_batch"):
        batch_id = llm.batch_submit([request("ch-2")])
        assert results(batch_id)["ch-2"] == {"ok": True, "text": "Text"}
    [sent] = sdk.requests
    assert sent["fallbacks"] == "default"
    assert sent["messages"] == sdk.batches[0][0]["params"]["messages"]
    columns = ("project", "batch", "profile", "effort", "chapter", "action", "stop_reason")
    assert [tuple(row[c] for c in columns) for row in usage_rows()] == [
        (slug, 1, "craft", "low", 2, "craft_batch", "refusal"),
        (slug, 0, "craft", "low", 2, "craft_batch", "end_turn"),
    ]


def test_a_batch_is_booked_once_however_often_it_is_read():
    batch = FakeBatch(usage={"input_tokens": 1000, "output_tokens": 5}).install()
    batch.fail = {"ch-2"}
    batch_id = llm.batch_submit([request("ch-1"), request("ch-2")])
    for _ in range(3):
        llm.batch_poll(batch_id)
    assert [row["chapter"] for row in usage_rows()] == [1, 2]  # A refused part is billed too


def test_a_batch_nobody_remembers_is_booked_as_before():
    FakeBatch(usage={"input_tokens": 1000, "output_tokens": 5}).install()
    batch_id = llm.batch_submit([request("ch-1")])
    with connect() as conn:
        conn.execute("DELETE FROM llm_batch_calls")
    llm.batch_poll(batch_id)
    assert len(usage_rows()) == 1


def test_a_failed_booking_is_made_up_for_by_the_next_poll(monkeypatch):
    FakeBatch(usage={"input_tokens": 1000, "output_tokens": 5}).install()
    batch_id = llm.batch_submit([request("ch-1")])

    def broken(*args, **kwargs):
        raise RuntimeError

    with monkeypatch.context() as patch:
        patch.setattr(tracker, "_belongs", broken)
        with usage_context(project="buch"):
            llm.batch_poll(batch_id)
    assert usage_rows() == []
    llm.batch_poll(batch_id)
    assert len(usage_rows()) == 1


def stored_answers() -> list[str]:
    with connect() as conn:
        rows = conn.execute("SELECT repeat_text FROM llm_batch_calls WHERE repeat_text NOT NULL")
        return [row[0] for row in rows]


def test_the_answer_goes_once_it_is_stored_and_forgotten_ones_with_it():
    batch_id = submit("ch-2")
    direct()
    results(batch_id)
    assert stored_answers() == ["direct"]
    with connect() as conn:  # Left by a deleted project
        conn.execute(
            "INSERT INTO llm_batch_calls (batch_id, custom_id, created_at, repeat_text)"
            " VALUES ('old', 'ch-1', '2026-01-01T00:00:00+00:00', 'alt')"
        )
    llm.batch_done(batch_id)
    assert stored_answers() == []


@pytest.mark.parametrize("structured", [True, False])
def test_text_from_before_a_fallback(monkeypatch, structured):
    """Structured: only the fallback model's answer counts. Plain text: it continued the first
    model's, so both belong together."""
    before, after = ('{"text": "ha', '{"text": "ganz"}') if structured else ("Halb", " und ganz")
    FakeSdk(([before, None, after], "end_turn")).install(monkeypatch)
    call = {"system": "s", "prompt": "p", "profile": "craft"}
    if structured:
        assert llm.complete_json(**call, schema=SCHEMA) == json.loads(after)
    else:
        assert llm.complete(**call) == before + after
