"""Thin wrapper around the Anthropic API. Replaceable in tests via set_llm()/set_stream_llm().

Request building lives in request.py, usage reporting in usage.py and the Batch API in
batch.py; their public names are re-exported here, so callers keep using `client`."""

import json
import socket
from collections.abc import Callable, Generator, Iterator
from contextlib import suppress
from contextvars import copy_context
from typing import Any

from app.config import get_settings
from app.errors import AppError
from app.llm.batch import (  # noqa: F401 (re-exported)
    anthropic_batch_poll,
    anthropic_batch_submit,
    batch_poll,
    batch_request,
    batch_submit,
    set_batch,
)
from app.llm.blocks import System
from app.llm.reading import current_cancel, read_in_thread
from app.llm.request import (  # noqa: F401 (re-exported)
    FALLBACK_BETA,
    Effort,
    _check_key,
    _client,
    _content,
    _request,
    _translate_errors,
    status_error,
)
from app.llm.usage import (  # noqa: F401 (re-exported)
    OMITTED_THINKING_TOKENS,
    _report_message,
    _report_partial,
    _thinking_tokens,
    report_usage,
)


def _text_of(message) -> str:
    if message.stop_reason == "refusal":
        raise AppError(422, "llm.refused")
    return "".join(block.text for block in message.content if block.type == "text").strip()


def anthropic_llm(*, model: str, **request: Any) -> str:
    """The other keyword arguments go to _request."""
    client = _client()
    params = _request(model=model, **request)
    with _translate_errors(model), client.beta.messages.stream(**params) as stream:
        try:
            message = stream.get_final_message()
        except BaseException:
            _report_partial(stream, model)
            raise
    _report_message(message, model)
    return _text_of(message)


def _hang_up(stream) -> None:
    """Ends the connection of a stream another thread reads. Only a shutdown wakes that thread on
    every system; closing the socket is left to it."""
    with suppress(OSError, AttributeError, KeyError):  # Already closed, or a fake without one
        sock = stream.response.extensions["network_stream"].get_extra_info("socket")
        if sock is not None:
            # Below TLS, whose state belongs to the reading thread
            socket.socket.shutdown(sock, socket.SHUT_RDWR)


def anthropic_stream_llm(*, model: str, **request: Any) -> Iterator[str]:
    client = _client()
    cancel = current_cancel()
    params = _request(model=model, **request)
    recorded = False
    received: list[str] = []
    with _translate_errors(model), client.beta.messages.stream(**params) as stream:
        try:
            # Never hung up on before the first event: it says what the prompt cost
            next(iter(stream), None)
            if cancel.is_set():
                return
            with cancel.ends_with(lambda: _hang_up(stream)):
                for piece in stream.text_stream:
                    received.append(piece)
                    yield piece
                final = stream.get_final_message()
            _report_message(final, model)
            recorded = True
        finally:
            # Aborted by the reader (generator closed) or failed mid-way: book what was used.
            if not recorded:
                _report_partial(stream, model, "".join(received))
    if final.stop_reason == "refusal":
        raise AppError(422, "llm.refused")
    if final.stop_reason == "max_tokens":
        raise AppError(422, "llm.too_long")


_llm: Callable[..., str] = anthropic_llm
_stream_llm: Callable[..., Iterator[str]] = anthropic_stream_llm


def set_llm(llm: Callable[..., str]) -> None:
    """For tests: replace the LLM call."""
    global _llm
    _llm = llm


def set_stream_llm(llm: Callable[..., Iterator[str]]) -> None:
    global _stream_llm
    _stream_llm = llm


def reset_llm() -> None:
    set_llm(anthropic_llm)
    set_stream_llm(anthropic_stream_llm)
    set_batch(anthropic_batch_submit, anthropic_batch_poll)


def complete(
    *,
    system: System,
    prompt: str,
    model: str | None = None,
    max_tokens: int = 16000,
    effort: Effort = "medium",
    prefix: str | None = None,
) -> str:
    """prefix: optional stable start of the user prompt, cached separately (see _content)."""
    _check_key(_llm is anthropic_llm)
    extra = {"prefix": prefix} if prefix else {}
    return _llm(
        system=system,
        prompt=prompt,
        model=model or get_settings().bookforge_model_analysis,
        max_tokens=max_tokens,
        effort=effort,
        **extra,
    )


def complete_json(
    *,
    system: System,
    prompt: str,
    schema: dict,
    model: str | None = None,
    max_tokens: int = 16000,
    effort: Effort = "medium",
    prefix: str | None = None,
) -> Any:
    """Response as JSON, guaranteed schema-conformant by output_config.format.
    prefix: as for complete()."""
    _check_key(_llm is anthropic_llm)
    extra = {"prefix": prefix} if prefix else {}
    text = _llm(
        system=system,
        prompt=prompt,
        model=model or get_settings().bookforge_model_analysis,
        max_tokens=max_tokens,
        effort=effort,
        schema=schema,
        **extra,
    )
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise AppError(502, "llm.invalid_json") from None


def stream(
    *,
    system: System,
    prompt: str,
    model: str | None = None,
    max_tokens: int = 64000,
    effort: Effort = "high",
    prefix: str | None = None,
) -> Generator[str]:
    """The pieces of the answer. While Claude is silent, an empty piece comes every tenth of a
    second: the moment to cancel, by closing the generator (see reading.py). The usage is booked
    to what `usage_context` says now, wherever the generator is read or closed."""
    _check_key(_stream_llm is anthropic_stream_llm)
    extra = {"prefix": prefix} if prefix else {}
    inner = _stream_llm(
        system=system,
        prompt=prompt,
        model=model or get_settings().bookforge_model_writer,
        max_tokens=max_tokens,
        effort=effort,
        **extra,
    )
    return read_in_thread(inner, copy_context())
