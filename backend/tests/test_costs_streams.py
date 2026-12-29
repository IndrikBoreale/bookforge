"""Cost tracking of aborted or failed streams and long-context prices (#137)."""

from types import SimpleNamespace

import pytest

from app.costs import pricing, tracker
from app.db import connect
from app.llm import client as llm

MODEL = "claude-opus-5-5"


class FakeStream:
    """Stands in for the SDK's message stream: yields text, then fails if asked to."""

    def __init__(self, pieces, fail=False, thinking=()):
        self.pieces = pieces
        self.fail = fail
        usage = {"input_tokens": 1000, "output_tokens": 1, "cache_read_input_tokens": 200}
        text = SimpleNamespace(type="text", text="".join(pieces))
        self.current_message_snapshot = SimpleNamespace(
            model=MODEL, usage=usage, content=[*thinking, text]
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return iter(())  # The snapshot is there from the start

    @property
    def text_stream(self):
        yield from self.pieces
        if self.fail:
            raise RuntimeError("connection dropped")

    def get_final_message(self):
        if self.fail:
            raise RuntimeError("connection dropped")
        usage = {"input_tokens": 1000, "output_tokens": 50}
        return SimpleNamespace(model=MODEL, usage=usage, stop_reason="end_turn", content=[])


@pytest.fixture
def fake_api(monkeypatch):
    holder = {}

    def stream(**params):
        return holder["stream"]

    fake_client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    monkeypatch.setattr(llm, "_client", lambda: fake_client)
    return holder


ARGS = {"system": "s", "prompt": "p", "model": MODEL, "max_tokens": 100, "effort": "low"}


def rows():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM llm_usage ORDER BY id")]


def test_failed_stream_records_partial_usage(fake_api):
    fake_api["stream"] = FakeStream(["a" * 40, "b" * 40], fail=True)
    received = []
    with tracker.usage_context(project="p1"), pytest.raises(RuntimeError):
        received.extend(llm.anthropic_stream_llm(**ARGS))
    assert len(received) == 2
    [row] = rows()
    assert (row["project"], row["input_tokens"], row["cache_read_tokens"]) == ("p1", 1000, 200)
    assert (
        row["output_tokens"] == 40
    )  # 80 characters received, 2.0 per token (costs/calibration.py)


def test_failed_call_records_partial_usage(fake_api):
    fake_api["stream"] = FakeStream(["x" * 12], fail=True)
    with pytest.raises(RuntimeError):
        llm.anthropic_llm(**ARGS)
    [row] = rows()
    assert (row["input_tokens"], row["output_tokens"]) == (1000, 6)


def test_failed_stream_counts_thinking(fake_api):
    """Thinking is billed as output: visible thinking text is estimated like text (#161)."""
    thought = SimpleNamespace(type="thinking", thinking="t" * 400, signature="sig")
    fake_api["stream"] = FakeStream(["a" * 40], fail=True, thinking=[thought])
    with pytest.raises(RuntimeError):
        list(llm.anthropic_stream_llm(**ARGS))
    [row] = rows()
    assert row["output_tokens"] == 200 + 20


def test_failed_call_counts_withheld_thinking(fake_api):
    """Omitted (empty) and redacted thinking blocks get the flat allowance each."""
    omitted = SimpleNamespace(type="thinking", thinking="", signature="")
    redacted = SimpleNamespace(type="redacted_thinking", data="opaque")
    fake_api["stream"] = FakeStream(["x" * 12], fail=True, thinking=[omitted, redacted])
    with pytest.raises(RuntimeError):
        llm.anthropic_llm(**ARGS)
    [row] = rows()
    assert row["output_tokens"] == 2 * llm.OMITTED_THINKING_TOKENS + 6


def test_complete_stream_is_recorded_once(fake_api):
    fake_api["stream"] = FakeStream(["done"])
    assert list(llm.anthropic_stream_llm(**ARGS)) == ["done"]
    assert [r["output_tokens"] for r in rows()] == [50]


def test_aborted_stream_is_booked_to_its_project(fake_api):
    """The reader stops early (client disconnect); the close runs outside the request
    context but the partial usage still goes to the project that started the stream."""
    fake_api["stream"] = FakeStream(["one ", "two ", "three"])
    llm.set_stream_llm(lambda **kw: llm.anthropic_stream_llm(**kw))
    with tracker.usage_context(project="p2", action="draft"):
        stream = llm.stream(system="s", prompt="p", model=MODEL)
        assert next(stream) == "one "
    stream.close()
    [row] = rows()
    assert (row["project"], row["action"], row["output_tokens"]) == ("p2", "draft", 2)


def test_long_context_price():
    # Haiku 5.5: $0.10 / $0.50 up to 100K prompt tokens, $0.50 / $2.50 above
    short = pricing.cost_usd("claude-haiku-5-5", input_tokens=100_000, output_tokens=1_000_000)
    assert short == pytest.approx(0.01 + 0.5)
    long = pricing.cost_usd(
        "claude-haiku-5-5", input_tokens=50_000, cache_read_tokens=60_000, output_tokens=1_000_000
    )
    assert long == pytest.approx(0.025 + 0.003 + 2.5)
    # Models without a tier and older pricing.json entries keep the base price
    assert (
        pricing.ModelPrice.model_validate(
            {"input": 1, "output": 2, "cache_read": 0, "cache_write": 0}
        ).long_context
        is None
    )
    assert pricing.cost_usd(MODEL, input_tokens=500_000) == pytest.approx(2)
