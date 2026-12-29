"""Thin wrapper around the Anthropic API. Replaceable in tests via set_llm()/set_stream_llm().

Request building lives in request.py, usage reporting in usage.py and the Batch API in
batch.py; their public names are re-exported here, so callers keep using `client`."""

import json
import logging
import socket
from collections.abc import Callable, Generator, Iterator
from contextlib import suppress
from contextvars import copy_context
from typing import Any

from app.config import get_settings
from app.errors import AppError
from app.llm import profiles
from app.llm.batch import (  # noqa: F401 (re-exported)
    anthropic_batch_poll,
    anthropic_batch_submit,
    batch_ask,
    batch_done,
    batch_is_there,
    batch_poll,
    batch_request,
    batch_submit,
    set_batch,
)
from app.llm.blocks import System
from app.llm.reading import answer_begun, current_cancel, read_in_thread
from app.llm.request import (  # noqa: F401 (re-exported)
    FALLBACK_BETA,
    WITHOUT_FALLBACK,
    Effort,
    _check_key,
    _client,
    _content,
    _request,
    _translate_errors,
    prompt_chars,
    status_error,
    stop_error,
)
from app.llm.usage import (  # noqa: F401 (re-exported)
    OMITTED_THINKING_TOKENS,
    _report_message,
    _report_partial,
    _thinking_tokens,
    report_usage,
    running_call,
)

log = logging.getLogger(__name__)


def _text_of(message, structured: bool) -> str:
    """The answer's text. After a refusal partway through, the refusing model's text comes first,
    then a `fallback` block. The fallback model continues a plain text, but starts a structured
    answer anew behind the unfinished JSON."""
    if error := stop_error(message.stop_reason):
        raise error
    texts: list[str] = []
    for block in message.content:
        if block.type == "text":
            texts.append(block.text)
        elif block.type == "fallback" and structured:
            texts.clear()
    return "".join(texts).strip()


def _final_message(stream):
    """The whole answer. The SDK also hands out what it has got if the connection was closed in
    the middle, and fails with an assertion if that was before the first event: then this raises
    instead, so the caller books a partial answer."""
    try:
        message = stream.get_final_message()
    except AssertionError:
        raise AppError(502, "llm.connection_error") from None
    if message.stop_reason is None:
        raise AppError(502, "llm.connection_error")
    return message


def anthropic_llm(*, model: str, **request: Any) -> str:
    """The other keyword arguments go to _request."""
    client = _client()
    params = _request(model=model, **request)
    with _translate_errors(model), client.beta.messages.stream(**params) as stream:
        try:
            message = _final_message(stream)
        except BaseException:
            _report_partial(stream, model)
            raise
    _report_message(message, model)
    return _text_of(message, structured=request.get("schema") is not None)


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
            answer_begun()
            with cancel.ends_with(lambda: _hang_up(stream)):
                for piece in stream.text_stream:
                    received.append(piece)
                    yield piece
                final = _final_message(stream)
            _report_message(final, model)
            recorded = True
        finally:
            # Aborted by the reader (generator closed) or failed mid-way: book what was used.
            if not recorded:
                _report_partial(stream, model, "".join(received))
    if error := stop_error(final.stop_reason):
        raise error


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


def _ask(
    system: System,
    prompt: str,
    model: str | None,
    max_tokens: int,
    effort: Effort,
    prefix: str | None,
    profile: str | None,
    schema: dict | None = None,
) -> str:
    _check_key(_llm is anthropic_llm)
    extra: dict[str, Any] = {"prefix": prefix} if prefix else {}
    if schema is not None:
        extra["schema"] = schema
    with running_call(profile, effort, prompt_chars(system, prompt, prefix)):
        return _llm(
            system=system,
            prompt=prompt,
            model=model or get_settings().bookforge_model_analysis,
            max_tokens=max_tokens,
            effort=effort,
            **extra,
        )


def complete(
    *,
    system: System,
    prompt: str,
    model: str | None = None,
    max_tokens: int = 16000,
    effort: Effort = "medium",
    prefix: str | None = None,
    profile: str | None = None,
) -> str:
    """prefix: optional stable start of the user prompt, cached separately (see _content).
    profile: the call profile the usage is booked with; it comes with `**profiles.kwargs(...)`.
    An empty answer raises `llm.empty`, so none is ever stored in place of a text."""
    text = _ask(system, prompt, model, max_tokens, effort, prefix, profile)
    if not text.strip():
        raise AppError(502, "llm.empty")
    return text


def complete_json(
    *,
    system: System,
    prompt: str,
    schema: dict,
    model: str | None = None,
    max_tokens: int = 16000,
    effort: Effort = "medium",
    prefix: str | None = None,
    profile: str | None = None,
    read: Callable[[Any], Any] | None = None,
    second_try: bool = True,
) -> Any:
    """Response as JSON, guaranteed schema-conformant by output_config.format; an invalid one, or
    a refusal of a model without server-side fallback, is asked again once from the next stronger
    model (`profiles.stronger_model`).
    prefix, profile: as for complete().
    read: turns the parsed JSON into the result; if it raises `llm.invalid_json`, the answer
    counts as invalid too.
    second_try: False for a call that is itself the second one."""

    def ask(model: str) -> Any:
        text = _ask(system, prompt, model, max_tokens, effort, prefix, profile, schema)
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            raise AppError(502, "llm.invalid_json") from None
        return read(data) if read else data

    first = model or get_settings().bookforge_model_analysis
    try:
        return ask(first)
    except AppError as exc:
        code = exc.detail["code"]
        refused = code == "llm.refused" and first.startswith(WITHOUT_FALLBACK)
        if profile is None or not second_try or not (code == "llm.invalid_json" or refused):
            raise
        stronger = profiles.stronger_model(profile, first)
        if stronger is None:
            raise
    log.warning("%s from %s for %s, asking %s", code, first, profile, stronger)
    return ask(stronger)


def stream(
    *,
    system: System,
    prompt: str,
    model: str | None = None,
    max_tokens: int = 64000,
    effort: Effort = "high",
    prefix: str | None = None,
    profile: str | None = None,
    begun: Callable[[], None] | None = None,
) -> Generator[str]:
    """The pieces of the answer. While Claude is silent, an empty piece comes every tenth of a
    second: the moment to cancel, by closing the generator (see reading.py). The usage is booked
    to what `usage_context` says now, wherever the generator is read or closed.
    profile: as for complete().
    begun: called once Claude has begun to answer (see reading.py `read_in_thread`)."""
    _check_key(_stream_llm is anthropic_stream_llm)
    extra = {"prefix": prefix} if prefix else {}
    with running_call(profile, effort, prompt_chars(system, prompt, prefix)):
        inner = _stream_llm(
            system=system,
            prompt=prompt,
            model=model or get_settings().bookforge_model_writer,
            max_tokens=max_tokens,
            effort=effort,
            **extra,
        )
        return read_in_thread(inner, copy_context(), begun)
