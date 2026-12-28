"""A stand-in for the Anthropic SDK client: calls go through the app's own client code, so a
test sees the exact requests and how a stop reason is treated. Nothing leaves this computer."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

from app.llm import batch, client

USAGE = {"input_tokens": 1000, "output_tokens": 50}
type Answer = tuple[str | list[str | None], str | None]
"""The text (or its blocks, None for the handover to a fallback model) and the stop reason;
None: the answer ended early, as when the connection is closed in the middle of a stream. The SDK
then hands out what it has got as if it were all."""


def _message(model: str, answer: Answer) -> SimpleNamespace:
    text, stop_reason = answer
    return SimpleNamespace(
        model=model,
        stop_reason=stop_reason,
        usage={**USAGE, "cache_creation": {"ephemeral_1h_input_tokens": 300}},
        content=[
            SimpleNamespace(type="fallback")
            if part is None
            else SimpleNamespace(type="text", text=part)
            for part in ([text] if isinstance(text, str) else text)
        ],
    )


class _Stream:
    def __init__(self, message: SimpleNamespace) -> None:
        self.message = message
        self.current_message_snapshot = message

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return iter(())

    @property
    def text_stream(self):
        yield from self.message.content[0].text.split("|")

    def get_final_message(self):
        return self.message


class FakeSdk:
    """`answer(params)` gives text and stop reason of every request, batch or not. A stream sends
    the pieces between `|`. `requests` holds what normal calls and streams sent, `batches` the
    requests of each submitted batch."""

    def __init__(self, answer: Callable[[dict[str, Any]], Answer] | Answer = ("ok", "end_turn")):
        self.answer = answer if callable(answer) else lambda params: answer
        self.requests: list[dict[str, Any]] = []
        self.batches: list[list[dict[str, Any]]] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))
        self.messages = SimpleNamespace(
            batches=SimpleNamespace(
                create=self._create, retrieve=self._retrieve, results=self._results
            )
        )

    def _stream(self, **params: Any) -> _Stream:
        self.requests.append(params)
        return _Stream(_message(params["model"], self.answer(params)))

    def _create(self, requests: list[dict[str, Any]]) -> SimpleNamespace:
        self.batches.append(requests)
        return SimpleNamespace(id=f"msgbatch_{len(self.batches)}")

    def _requests_of(self, batch_id: str) -> list[dict[str, Any]]:
        return self.batches[int(batch_id.removeprefix("msgbatch_")) - 1]

    def _retrieve(self, batch_id: str) -> SimpleNamespace:
        created = datetime(2026, 12, 27, tzinfo=UTC)
        done = len(self._requests_of(batch_id))
        return SimpleNamespace(
            processing_status="ended",
            created_at=created,
            ended_at=created + timedelta(minutes=3),
            archived_at=None,
            results_url=f"https://api.anthropic.com/v1/messages/batches/{batch_id}/results",
            request_counts=SimpleNamespace(
                processing=0, succeeded=done, errored=0, canceled=0, expired=0
            ),
        )

    def _results(self, batch_id: str):
        for request in self._requests_of(batch_id):
            message = _message(request["params"]["model"], self.answer(request["params"]))
            yield SimpleNamespace(
                custom_id=request["custom_id"],
                result=SimpleNamespace(type="succeeded", message=message),
            )

    def install(self, monkeypatch) -> "FakeSdk":
        monkeypatch.setattr(client, "_client", lambda: self)
        monkeypatch.setattr(batch, "_client", lambda: self)
        # Wrapped, so the app does not ask for an API key
        client.set_llm(lambda **kwargs: client.anthropic_llm(**kwargs))
        client.set_stream_llm(lambda **kwargs: client.anthropic_stream_llm(**kwargs))
        client.set_batch(
            lambda requests: batch.anthropic_batch_submit(requests),
            lambda batch_id: batch.anthropic_batch_poll(batch_id),
        )
        return self
