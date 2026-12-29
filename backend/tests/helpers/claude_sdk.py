"""A stand-in for the Anthropic SDK client: calls go through the app's own client code, so a
test sees the exact requests and how a stop reason is treated. Nothing leaves this computer."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

from app.llm import batch, client

USAGE = {"input_tokens": 1000, "output_tokens": 50}


@dataclass(frozen=True)
class Handover:
    """A model declined and another one goes on."""

    category: str | None = None
    to: str = "claude-opus-4-8"


type Answer = tuple[str | list[str | None | Handover], str | None]
"""The text (or its blocks, with a Handover to a fallback model between them, None for any) and
the stop reason; None: the answer ended early, as when the connection is closed in the middle of a
stream. The SDK then hands out what it has got as if it were all."""


def _usage(output: int, **more: Any) -> SimpleNamespace:
    cache = SimpleNamespace(ephemeral_1h_input_tokens=300)
    return SimpleNamespace(**{**USAGE, "output_tokens": output}, cache_creation=cache, **more)


def _message(model: str, answer: Answer) -> SimpleNamespace:
    """As the API reports it: `usage` is that of the last attempt, `iterations` has them all (but
    comes only with the end of the answer). An attempt wrote 50 tokens, or none without a text."""
    parts, stop_reason = answer
    content, attempts = [], [[model, 0]]
    for part in [parts] if isinstance(parts, str) else parts:
        if isinstance(part, str):
            content.append(SimpleNamespace(type="text", text=part))
            attempts[-1][1] = USAGE["output_tokens"]
            continue
        hop = part or Handover()
        content.append(
            SimpleNamespace(
                type="fallback",
                from_=SimpleNamespace(model=attempts[-1][0]),
                to=SimpleNamespace(model=hop.to),
                trigger=SimpleNamespace(type="refusal", category=hop.category),
            )
        )
        attempts.append([hop.to, 0])
    usage = _usage(attempts[-1][1])
    if stop_reason is not None:
        usage.iterations = [_usage(output, type="message", model=name) for name, output in attempts]
        if len(attempts) > 1:
            usage.iterations[-1].type = "fallback_message"
    return SimpleNamespace(
        model=attempts[-1][0], stop_reason=stop_reason, usage=usage, content=content
    )


class _Stream:
    """The snapshot grows while the text is read, like that of the SDK."""

    def __init__(self, model: str, message: SimpleNamespace) -> None:
        self.message = message
        self.current_message_snapshot = SimpleNamespace(
            model=model, stop_reason=None, usage=_usage(1), content=[]
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return iter(())

    @property
    def text_stream(self):
        snapshot = self.current_message_snapshot
        for block in self.message.content:
            if block.type == "fallback":
                snapshot.content.append(block)
                snapshot.model = block.to.model
                continue
            growing = SimpleNamespace(type="text", text="")
            snapshot.content.append(growing)
            for piece in block.text.split("|"):
                growing.text += piece
                yield piece

    def get_final_message(self):
        self.current_message_snapshot = self.message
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
        return _Stream(params["model"], _message(params["model"], self.answer(params)))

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
