"""M32: a refused part of a batch is asked once more as a direct call (llm/batch_repeat.py)."""

import pytest

from app.costs import tracker
from app.costs.tracker import UsageContext, usage_context
from app.db import connect
from app.errors import AppError
from app.llm import client as llm
from tests.helpers.claude_sdk import FakeSdk
from tests.helpers.llm import FakeBatch, FakeLLM

REFUSED = {"ok": False, "error": "llm.refused"}


def request(custom_id: str, prompt: str = "Seite") -> dict:
    return llm.batch_request(
        custom_id, system="s", prompt=f"{prompt} {custom_id}", effort="low", profile="craft"
    )


def submit(*custom_ids: str, fail: tuple[str, ...] = ("ch-2",)) -> str:
    batch = FakeBatch(lambda custom_id, params: f"batch {custom_id}").install()
    batch.fail = set(fail)
    return llm.batch_submit([request(c) for c in custom_ids])


def direct(answer="direct") -> FakeLLM:
    return FakeLLM({"Seite": answer}, strict=True).install()


def refuse(call):
    raise AppError(422, "llm.refused")


def poll(batch_id: str, rebuild=request) -> dict:
    return llm.batch_poll(batch_id, rebuild)


def test_only_the_refused_part_is_asked_once_more_and_its_answer_is_kept():
    batch_id = submit("ch-1", "ch-2")
    fake = direct()
    for _ in range(3):  # Later polls, also of a restarted app, hand out the same answer
        results = poll(batch_id)["results"]
        assert results["ch-1"] == {"ok": True, "text": "batch ch-1"}
        assert results["ch-2"] == {"ok": True, "text": "direct"}
    [call] = fake.calls
    assert call["prompt"] == "Seite ch-2" and call["effort"] == "low"


def test_a_poll_during_the_repeat_waits_and_asks_nothing():
    batch_id = submit("ch-2")
    meanwhile = []

    def answer(call):
        meanwhile.append(poll(batch_id))
        return "direct"

    fake = direct(answer)
    assert poll(batch_id)["results"]["ch-2"]["text"] == "direct"
    assert [m["status"] for m in meanwhile] == ["in_progress"] and "results" not in meanwhile[0]
    assert len(fake.calls) == 1


@pytest.mark.parametrize("code", ["llm.refused", "llm.rate_limited", "llm.too_long"])
def test_a_failed_repeat_leaves_the_part_refused_for_good(code):
    batch_id = submit("ch-2")

    def fail(call):
        raise AppError(502, code)

    fake = direct(fail)
    assert poll(batch_id)["results"]["ch-2"] == REFUSED
    assert poll(batch_id)["results"]["ch-2"] == REFUSED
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
    assert poll(batch_id)["results"]["ch-2"] == REFUSED
    assert fake.calls == []


def test_a_changed_request_is_not_asked_with_another_text():
    batch_id = submit("ch-2")
    fake = direct()
    changed = poll(batch_id, lambda custom_id: request(custom_id, "Neue Seite"))
    assert changed["results"]["ch-2"] == REFUSED
    assert poll(batch_id, lambda custom_id: None)["results"]["ch-2"] == REFUSED
    assert fake.calls == []


@pytest.mark.parametrize("error", ["batch.errored", "batch.expired", "llm.too_long"])
def test_other_failures_are_not_repeated(error):
    batch = FakeBatch().install()
    batch.results = {"ch-2": {"ok": False, "error": error}}
    batch_id = llm.batch_submit([request("ch-2")])
    fake = direct()
    assert poll(batch_id)["results"]["ch-2"] == {"ok": False, "error": error}
    assert fake.calls == []


def test_nothing_is_repeated_without_a_way_to_rebuild_or_a_remembered_request():
    batch_id = submit("ch-2")
    fake = direct()
    assert llm.batch_poll(batch_id)["results"]["ch-2"] == REFUSED
    with connect() as conn:
        conn.execute("DELETE FROM llm_batch_calls")
    assert poll(batch_id)["results"]["ch-2"] == REFUSED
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
        results = poll(batch_id)["results"]
    assert results["ch-1"]["ok"]
    assert results["ch-2"]["error"] == "costs.budget_exceeded"
    assert results["ch-2"]["params"]["limit"] == 0.01
    assert fake.calls == []
    tracker.set_budget(slug, 100)
    with usage_context(project=slug):
        assert poll(batch_id)["results"]["ch-2"]["text"] == "direct"


def test_the_repeat_has_the_fallback_and_is_booked_at_the_normal_price(project, monkeypatch):
    def answer(params):
        return ("Text", "end_turn") if "fallbacks" in params else ("", "refusal")

    sdk = FakeSdk(answer).install(monkeypatch)
    slug = project["slug"]
    with usage_context(project=slug, action="craft_batch"):
        batch_id = llm.batch_submit([request("ch-2")])
        assert poll(batch_id)["results"]["ch-2"] == {"ok": True, "text": "Text"}
    [sent] = sdk.requests
    assert sent["fallbacks"] == "default"
    assert sent["messages"] == sdk.batches[0][0]["params"]["messages"]
    with connect() as conn:
        rows = conn.execute(
            "SELECT batch, profile, effort, chapter, action, stop_reason FROM llm_usage"
            " WHERE project = ? ORDER BY id",
            (slug,),
        ).fetchall()
    assert [tuple(r) for r in rows] == [
        (1, "craft", "low", 2, "craft_batch", "refusal"),
        (0, "craft", "low", 2, "craft_batch", "end_turn"),
    ]
