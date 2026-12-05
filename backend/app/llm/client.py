"""Thin wrapper around the Anthropic API. Replaceable in tests via set_llm()/set_stream_llm()."""

import json
import logging
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Literal

from app.config import get_settings
from app.costs import tracker
from app.errors import AppError

log = logging.getLogger(__name__)

Effort = Literal["low", "medium", "high", "xhigh", "max"]

# If the safety filters refuse, a fallback model takes over on the server side.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _client():
    import anthropic

    settings = get_settings()
    if not settings.api_key_configured:
        raise AppError(400, "llm.no_api_key")
    return anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())


# A system prompt is one text or a list of cache blocks, stable ones first
# (generation/context.py system_blocks).
System = str | list[str]
# The API allows four cache markers per request; the user prefix takes one.
MAX_SYSTEM_MARKERS = 2


def system_text(system: System) -> str:
    """The system prompt as one text (tests, fakes, estimates)."""
    return system if isinstance(system, str) else "\n\n".join(system)


def _system(system: System) -> list[dict[str, Any]]:
    """One text block per entry, each with a cache marker: a change in a later block (the
    Bible) leaves the earlier ones (script, style) readable from the cache. Entries past
    MAX_SYSTEM_MARKERS join the last block."""
    blocks = [system] if isinstance(system, str) else [b for b in system if b]
    if len(blocks) > MAX_SYSTEM_MARKERS:
        keep = MAX_SYSTEM_MARKERS - 1
        blocks = [*blocks[:keep], "\n\n".join(blocks[keep:])]
    return [{"type": "text", "text": b, "cache_control": {"type": "ephemeral"}} for b in blocks]


def _request(
    *,
    system: System,
    prompt: str,
    model: str,
    max_tokens: int,
    effort: Effort,
    schema: dict | None,
    prefix: str | None = None,
) -> dict[str, Any]:
    output_config: dict[str, Any] = {"effort": effort}
    if schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    return {
        "model": model,
        "max_tokens": max_tokens,
        # System prompt as blocks with cache markers: style, script and Bible stay the same
        # across several calls and are reused more cheaply this way.
        "system": _system(system),
        "messages": [{"role": "user", "content": _content(prompt, prefix)}],
        "output_config": output_config,
        "betas": [FALLBACK_BETA],
        "fallbacks": "default",
    }


def _content(prompt: str, prefix: str | None) -> str | list[dict[str, Any]]:
    """User message. A stable prefix (e.g. the chapter context) gets its own cache marker,
    so several calls that only differ in the rest of the prompt read it from the cache."""
    if not prefix:
        return prompt
    return [
        {"type": "text", "text": prefix, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": prompt},
    ]


@contextmanager
def _translate_errors(model: str):
    import anthropic

    try:
        yield
    except anthropic.AuthenticationError:
        raise AppError(400, "llm.auth_failed") from None
    except anthropic.PermissionDeniedError:
        raise AppError(400, "llm.permission_denied") from None
    except anthropic.NotFoundError:
        raise AppError(400, "llm.model_not_found", model=model) from None
    except anthropic.RateLimitError:
        raise AppError(429, "llm.rate_limited") from None
    except anthropic.APIStatusError as exc:
        raise status_error(exc.status_code, str(exc)) from None
    except anthropic.APIConnectionError:
        raise AppError(502, "llm.connection_error") from None


def status_error(status: int, message: str) -> AppError:
    """Maps an API status error that has no dedicated exception class to a message key."""
    if status == 400 and "credit balance" in message.lower():
        # The API reports exhausted prepaid credits as a plain 400 invalid_request_error.
        return AppError(402, "llm.credits_exhausted")
    if status == 529:
        return AppError(503, "llm.overloaded")
    return AppError(502, "llm.api_error", status=status)


def report_usage(
    model: str, usage: Any, *, batch: bool = False, chapter: int | None = None
) -> None:
    """Record the tokens of one call (M13). Tracking errors never break the actual call."""
    try:
        tracker.record(model, usage, batch=batch, chapter=chapter)
    except Exception:
        log.exception("Recording LLM usage failed")


def _report_message(message, model: str) -> None:
    report_usage(getattr(message, "model", None) or model, message.usage)


# Thinking tokens assumed for a thinking block whose text is not returned (display "omitted",
# the default on current models, or a redacted block). Same allowance as costs/estimate.py.
OMITTED_THINKING_TOKENS = 4000


def _thinking_tokens(blocks) -> int:
    """Estimated thinking output of the blocks received so far: visible thinking text at about
    four characters per token, a flat allowance for each block whose text is withheld."""
    chars = blocks_without_text = 0
    for block in blocks:
        kind = getattr(block, "type", None)
        if kind == "thinking":
            thinking = getattr(block, "thinking", "") or ""
            chars += len(thinking)
            blocks_without_text += not thinking
        elif kind == "redacted_thinking":
            blocks_without_text += 1
    return -(-chars // 4) + blocks_without_text * OMITTED_THINKING_TOKENS


def _report_partial(stream, model: str, text: str | None = None) -> None:
    """Usage of a stream that aborted or failed mid-way. Input and cache tokens come from the
    message snapshot; output tokens are only counted at the end, so they are estimated from
    the text and thinking received so far (see _thinking_tokens)."""
    try:
        snapshot = stream.current_message_snapshot
    except Exception:  # no message_start yet: nothing was billed
        return
    blocks = getattr(snapshot, "content", None) or []
    if text is None:
        text = "".join(getattr(b, "text", "") for b in blocks)
    usage = tracker.usage_dict(snapshot.usage)
    estimate = -(-len(text) // 4) + _thinking_tokens(blocks)
    usage["output_tokens"] = max(usage["output_tokens"], estimate)
    report_usage(getattr(snapshot, "model", None) or model, usage)


def _text_of(message) -> str:
    if message.stop_reason == "refusal":
        raise AppError(422, "llm.refused")
    return "".join(block.text for block in message.content if block.type == "text").strip()


def anthropic_llm(
    *,
    system: System,
    prompt: str,
    model: str,
    max_tokens: int,
    effort: Effort,
    schema: dict | None = None,
    prefix: str | None = None,
) -> str:
    client = _client()
    params = _request(
        system=system,
        prompt=prompt,
        model=model,
        max_tokens=max_tokens,
        effort=effort,
        schema=schema,
        prefix=prefix,
    )
    with _translate_errors(model), client.beta.messages.stream(**params) as stream:
        try:
            message = stream.get_final_message()
        except BaseException:
            _report_partial(stream, model)
            raise
    _report_message(message, model)
    return _text_of(message)


def anthropic_stream_llm(
    *,
    system: System,
    prompt: str,
    model: str,
    max_tokens: int,
    effort: Effort,
    prefix: str | None = None,
) -> Iterator[str]:
    client = _client()
    params = _request(
        system=system,
        prompt=prompt,
        model=model,
        max_tokens=max_tokens,
        effort=effort,
        schema=None,
        prefix=prefix,
    )
    recorded = False
    received: list[str] = []
    with _translate_errors(model), client.beta.messages.stream(**params) as stream:
        try:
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


def _check_key(real: bool) -> None:
    if real and not get_settings().api_key_configured:
        raise AppError(400, "llm.no_api_key")
    tracker.check_budget()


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
) -> Iterator[str]:
    """prefix: as for complete()."""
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
    return _with_context(inner, tracker.current())


def _with_context(inner: Iterator[str], ctx: tracker.UsageContext) -> Iterator[str]:
    """Each step of a streaming response may run in a fresh context copy (threadpool), so
    the usage context captured at call time is restored around every step, including the
    close of an aborted stream, which books its partial usage."""
    it = iter(inner)
    try:
        while True:
            with tracker.usage_context(ctx):
                try:
                    piece = next(it)
                except StopIteration:
                    return
            yield piece
    finally:
        close = getattr(it, "close", None)
        if close is not None:
            with tracker.usage_context(ctx):
                close()


# --- Batch API (half price, asynchronous: whole-book translation, "Propose all") ---


def batch_request(
    custom_id: str,
    *,
    system: System,
    prompt: str,
    schema: dict | None = None,
    model: str | None = None,
    max_tokens: int = 32000,
    effort: Effort = "medium",
    prefix: str | None = None,
) -> dict[str, Any]:
    """One request for the Batch API. Without betas/fallbacks: the Batch API rejects them.
    prefix: as for complete(); the Batch API reads cached prefixes too."""
    params = _request(
        system=system,
        prompt=prompt,
        model=model or get_settings().bookforge_model_writer,
        max_tokens=max_tokens,
        effort=effort,
        schema=schema,
        prefix=prefix,
    )
    params.pop("betas")
    params.pop("fallbacks")
    return {"custom_id": custom_id, "params": params}


def anthropic_batch_submit(requests: list[dict[str, Any]]) -> str:
    client = _client()
    model = requests[0]["params"]["model"] if requests else ""
    with _translate_errors(model):
        return client.messages.batches.create(requests=requests).id


def anthropic_batch_poll(batch_id: str) -> dict[str, Any]:
    """Status of a batch. When finished, also the results per custom_id:
    {"ok": True, "text": ...} or {"ok": False, "error": message-key}."""
    client = _client()
    with _translate_errors(""):
        batch = client.messages.batches.retrieve(batch_id)
        counts = batch.request_counts
        info: dict[str, Any] = {
            "status": "ended" if batch.processing_status == "ended" else "in_progress",
            "counts": {
                "processing": counts.processing,
                "succeeded": counts.succeeded,
                "errored": counts.errored + counts.canceled + counts.expired,
            },
        }
        if info["status"] != "ended":
            return info
        results: dict[str, dict[str, Any]] = {}
        for item in client.messages.batches.results(batch_id):
            result = item.result
            if result.type == "succeeded":
                message = result.message
                if message.stop_reason == "refusal":
                    entry = {"ok": False, "error": "llm.refused"}
                elif message.stop_reason == "max_tokens":
                    entry = {"ok": False, "error": "llm.too_long"}
                else:
                    text = "".join(b.text for b in message.content if b.type == "text")
                    entry = {"ok": True, "text": text}
                # Billed in every case, so the usage travels along for cost tracking.
                entry["model"] = message.model
                entry["usage"] = tracker.usage_dict(message.usage)
                results[item.custom_id] = entry
            else:
                # i18n-codes: batch.errored batch.canceled batch.expired
                results[item.custom_id] = {"ok": False, "error": f"batch.{result.type}"}
        info["results"] = results
        return info


_batch_submit: Callable[[list[dict[str, Any]]], str] = anthropic_batch_submit
_batch_poll: Callable[[str], dict[str, Any]] = anthropic_batch_poll


def set_batch(submit: Callable[..., str], poll: Callable[..., dict[str, Any]]) -> None:
    """For tests: replace the Batch API."""
    global _batch_submit, _batch_poll
    _batch_submit, _batch_poll = submit, poll


def batch_submit(requests: list[dict[str, Any]]) -> str:
    _check_key(_batch_submit is anthropic_batch_submit)
    return _batch_submit(requests)


_CHAPTER_ID = re.compile(r"^ch-(\d+)$")


def batch_poll(batch_id: str) -> dict[str, Any]:
    """Results are fetched once when the batch has ended; their usage is recorded then."""
    if _batch_poll is anthropic_batch_poll and not get_settings().api_key_configured:
        raise AppError(400, "llm.no_api_key")
    info = _batch_poll(batch_id)
    for custom_id, result in (info.get("results") or {}).items():
        if result.get("usage"):
            match = _CHAPTER_ID.match(custom_id)
            report_usage(
                result.get("model") or "",
                result["usage"],
                batch=True,
                chapter=int(match[1]) if match else None,
            )
    return info
