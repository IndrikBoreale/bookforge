"""What an attempt cost that Claude declined before a server-side fallback answered (#509)."""

from types import SimpleNamespace

import pytest

from app.costs import pricing
from app.db import connect
from app.llm import client as llm
from app.llm import profiles, usage
from tests.helpers.claude_sdk import FakeSdk, Handover

ASK = {"system": "Buch", "prompt": "Aufgabe"}
OPUS, SONNET, OTHER = "claude-opus-5-5", "claude-sonnet-5", "claude-opus-4-8"
BILLED = ("bio", "frontier_llm", "reasoning_extraction")
FREE = ("cyber", "cryptanalysis", "general_harms", None)


def rows() -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM llm_usage ORDER BY id")]


def ask() -> str:
    return llm.complete(**ASK, **(profiles.kwargs("draft") | {"model": OPUS}))


def stream():
    return llm.stream(**ASK, **(profiles.kwargs("draft") | {"model": OPUS}))


def listen() -> str:
    return "".join(stream())


@pytest.mark.parametrize("call", [ask, listen])
def test_an_attempt_declined_partway_is_recorded_with_its_own_model_and_price(monkeypatch, call):
    FakeSdk((["Halb", Handover("cyber"), " und ganz"], "end_turn")).install(monkeypatch)
    assert call() == "Halb und ganz"
    answered, declined = rows()
    assert (answered["model"], declined["model"]) == (OTHER, OPUS)
    assert (answered["stop_reason"], declined["stop_reason"]) == ("end_turn", "refusal")
    for row in (answered, declined):
        tokens = {"input_tokens": 1000, "output_tokens": 50}
        assert {name: row[name] for name in tokens} == tokens
        assert (row["profile"], row["effort"]) == ("draft", "high")
        price = pricing.cost_usd(row["model"], **tokens, cache_write_1h_tokens=300)
        assert row["cost_usd"] == pytest.approx(price)
    # The time is that of the whole call, not of this attempt
    assert answered["duration_ms"] is not None and declined["duration_ms"] is None


@pytest.mark.parametrize("call", [ask, listen])
@pytest.mark.parametrize("category", [*BILLED, *FREE])
def test_an_attempt_declined_before_any_output_counts_if_it_is_billed(monkeypatch, call, category):
    FakeSdk(([Handover(category), "Ganz"], "end_turn")).install(monkeypatch)
    assert call() == "Ganz"
    answered, *declined = rows()
    assert answered["model"] == OTHER
    assert [(r["model"], r["output_tokens"]) for r in declined] == (
        [(OPUS, 0)] if category in BILLED else []
    )


def test_every_declined_attempt_counts_by_its_own_category(monkeypatch):
    answer = [Handover("cyber", to=SONNET), Handover("bio"), "Ganz"]
    FakeSdk((answer, "end_turn")).install(monkeypatch)
    ask()
    assert [r["model"] for r in rows()] == [OTHER, SONNET]


@pytest.mark.parametrize("last", ["message", "fallback_message"])
def test_the_last_attempt_is_not_counted_twice_if_all_declined(monkeypatch, last):
    sdk = FakeSdk((["Halb", Handover("bio")], "refusal")).install(monkeypatch)
    stream_of = sdk.beta.messages.stream

    def answered(**params):
        found = stream_of(**params)
        found.message.usage.iterations[-1].type = last
        return found

    sdk.beta.messages.stream = answered
    with pytest.raises(Exception, match="llm.refused"):
        ask()
    assert [(r["model"], r["output_tokens"]) for r in rows()] == [(OTHER, 0), (OPUS, 50)]


def test_without_a_fallback_there_is_one_row(monkeypatch):
    FakeSdk().install(monkeypatch)
    ask()
    listen()
    assert [r["model"] for r in rows()] == [OPUS, OPUS]


def test_the_answer_of_a_fallback_has_its_own_cache_writes(monkeypatch):
    """In a stream the split by lifetime at the top is still that of the first attempt."""
    sdk = FakeSdk((["Halb", Handover(), " ganz"], "end_turn")).install(monkeypatch)
    stream_of = sdk.beta.messages.stream

    def answered(**params):
        found = stream_of(**params)
        total = found.message.usage
        total.cache_creation = SimpleNamespace(ephemeral_1h_input_tokens=9999)
        return found

    sdk.beta.messages.stream = answered
    ask()
    assert [r["cache_write_1h_tokens"] for r in rows()] == [300, 300]


# --- Aborted: the attempts are reported only with the end of an answer ----------------------


def cancelled_after(pieces: int) -> list[dict]:
    reading = stream()
    read = 0
    while read < pieces:
        read += bool(next(reading))
    reading.close()
    return rows()


def test_an_aborted_answer_after_a_handover_is_split_between_the_models(monkeypatch):
    first, second = "a" * 400, "b" * 100
    FakeSdk(([first, Handover("cyber"), f"{second}|rest"], "end_turn")).install(monkeypatch)
    answered, declined = cancelled_after(2)
    assert (answered["model"], answered["stop_reason"]) == (OTHER, "aborted")
    assert (declined["model"], declined["stop_reason"]) == (OPUS, "refusal")
    # 2.0 characters per token; the second model read what the first one wrote
    assert (declined["input_tokens"], declined["output_tokens"]) == (1000, 200)
    assert (answered["input_tokens"], answered["output_tokens"]) == (1200, 50)


@pytest.mark.parametrize("category", [*BILLED, *FREE])
def test_an_aborted_answer_after_an_attempt_without_output(monkeypatch, category):
    FakeSdk(([Handover(category), "Ganz| und gar"], "end_turn")).install(monkeypatch)
    answered, *declined = cancelled_after(1)
    assert (answered["model"], answered["input_tokens"]) == (OTHER, 1000)
    assert [(r["model"], r["input_tokens"], r["output_tokens"]) for r in declined] == (
        [(OPUS, 1000, 0)] if category in BILLED else []
    )


def test_a_connection_lost_after_a_handover(monkeypatch):
    FakeSdk((["Halb", Handover(), "ganz"], None)).install(monkeypatch)
    with pytest.raises(Exception, match="llm.connection_error"):
        ask()
    assert [r["model"] for r in rows()] == [OTHER, OPUS]


def test_an_unreadable_report_of_the_attempts_breaks_nothing(monkeypatch):
    FakeSdk((["Halb", Handover(), " ganz"], "end_turn")).install(monkeypatch)
    monkeypatch.setattr(usage, "_declined", lambda *args: 1 / 0)
    assert ask() == "Halb ganz"
    assert len(rows()) == 1


def test_an_aborted_answer_with_an_unreadable_handover_is_still_booked(monkeypatch):
    sdk = FakeSdk((["Halb", Handover(), "ganz| und gar"], "end_turn")).install(monkeypatch)
    stream_of = sdk.beta.messages.stream

    def answered(**params):
        found = stream_of(**params)
        del found.message.content[1].from_
        return found

    sdk.beta.messages.stream = answered
    [row] = cancelled_after(2)
    assert (row["model"], row["input_tokens"], row["stop_reason"]) == (OTHER, 1000, "aborted")


def test_an_attempt_without_a_split_of_its_cache_writes_takes_that_of_the_answer(monkeypatch):
    sdk = FakeSdk((["Halb", Handover(), " ganz"], "end_turn")).install(monkeypatch)
    stream_of = sdk.beta.messages.stream

    def answered(**params):
        found = stream_of(**params)
        for entry, written in zip(found.message.usage.iterations, (200, 5000), strict=True):
            entry.cache_creation, entry.cache_creation_input_tokens = None, written
        return found

    sdk.beta.messages.stream = answered
    ask()
    # Never more than the attempt wrote at all
    found = [(r["cache_write_tokens"], r["cache_write_1h_tokens"]) for r in rows()]
    assert found == [(5000, 300), (200, 200)]
