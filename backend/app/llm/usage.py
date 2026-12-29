"""Usage reporting of LLM calls, including the estimate for streams that end early."""

import logging
import math
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from sqlite3 import Connection
from typing import Any

from app.costs import tracker
from app.costs.tracker import CallInfo

log = logging.getLogger(__name__)


# Stop reason of an answer that was cancelled or failed before Claude ended it
ABORTED = "aborted"


@dataclass(frozen=True)
class _Running:
    info: CallInfo
    started: float


_running: ContextVar[_Running | None] = ContextVar("bookforge_llm_call", default=None)


@contextmanager
def running_call(profile: str | None, effort: str, prompt_chars: int) -> Iterator[None]:
    """Whatever is reported within belongs to this call, so its profile need not be passed
    through the functions that make the call (real or fake)."""
    if profile is None:
        log.warning("A Claude call without a call profile")
    info = CallInfo(profile=profile, effort=effort, prompt_chars=prompt_chars)
    token = _running.set(_Running(info, time.monotonic()))
    try:
        yield
    finally:
        _running.reset(token)


def _current_info() -> CallInfo:
    running = _running.get()
    if running is None:
        return CallInfo()
    milliseconds = round((time.monotonic() - running.started) * 1000)
    return replace(running.info, duration_ms=milliseconds)


def report_usage(
    model: str,
    usage: Any,
    *,
    batch: bool = False,
    chapter: int | None = None,
    stop_reason: str | None = None,
    info: CallInfo | None = None,
    once: Callable[[Connection], bool] | None = None,
) -> None:
    """Record the tokens of one call (M13). `info` defaults to the running call's, `once` as for
    `tracker.record`. Tracking errors never break the actual call."""
    try:
        info = info or _current_info()
        if stop_reason is not None:
            info = replace(info, stop_reason=stop_reason)
        tracker.record(model, usage, batch=batch, chapter=chapter, info=info, once=once)
    except Exception:
        log.exception("Recording LLM usage failed")


# Refusals that are billed although nothing was written (docs, "Refusals and fallback pricing",
# read 2026-12-29); one partway through an answer always is
BILLED_REFUSALS = ("bio", "frontier_llm", "reasoning_extraction")
REFUSAL = "refusal"


def _report_message(message, model: str) -> None:
    """The top-level usage describes only the attempt that answered. What a model was paid that
    declined before a server-side fallback is one more row each, with its own model and price."""
    answered = _entries(message.usage, "fallback_message")
    report_usage(
        getattr(message, "model", None) or model,
        # In a stream the top level keeps the cache writes by lifetime of the first attempt
        _own_usage(answered[-1], message.usage) if answered else message.usage,
        stop_reason=message.stop_reason,
    )
    _report_declined(message, model)


def _entries(usage: Any, kind: str) -> list[Any]:
    entries = getattr(usage, "iterations", None) or []
    return [entry for entry in entries if getattr(entry, "type", None) == kind]


def _own_usage(entry: Any, whole: Any) -> dict[str, int]:
    """The usage of one attempt. If it does not say how long its cache writes live, that of the
    whole answer does: each attempt sent the same markers."""
    usage = tracker.usage_dict(entry)
    if getattr(entry, "cache_creation", None) is None:
        long = tracker.usage_dict(whole)["cache_write_1h_tokens"]
        usage["cache_write_1h_tokens"] = min(long, usage["cache_write_tokens"])
    return usage


def _handovers(message) -> list[Any]:
    return [b for b in message.content if getattr(b, "type", None) == "fallback"]


def _report_declined(message, model: str) -> None:
    try:
        declined = _declined(message, model)
    except Exception:  # The answer is there and its own usage recorded
        log.exception("Reading the declined attempts failed")
        return
    for name, usage in declined:
        _report_attempt(name, usage)


def _report_attempt(model: str, usage: Any) -> None:
    # The time of this attempt alone is not known
    info = replace(_current_info(), duration_ms=None)
    report_usage(model, usage, stop_reason=REFUSAL, info=info)


def _is_billed(output: int, handover: Any) -> bool:
    trigger = getattr(handover, "trigger", None)
    return output > 0 or getattr(trigger, "category", None) in BILLED_REFUSALS


def _declined(message, model: str) -> list[tuple[str, Any]]:
    """Model and usage of each billed attempt that was declined before another model went on. Each
    `fallback` block follows the attempt it is about."""
    handovers = _handovers(message)
    entries = _entries(message.usage, "message")
    if not _entries(message.usage, "fallback_message"):
        entries = entries[: len(handovers)]  # The last one is the answer itself
    found = []
    for i, entry in enumerate(entries):
        handover = handovers[i] if i < len(handovers) else None
        if _is_billed(entry.output_tokens or 0, handover):
            found.append((entry.model or model, _own_usage(entry, message.usage)))
    return found


# Thinking tokens assumed for a thinking block whose text is not returned (display "omitted",
# the default on current models, or a redacted block). Same allowance as costs/estimate.py.
OMITTED_THINKING_TOKENS = 4000


def _tokens(chars: int, model: str) -> int:
    from app.costs import calibration  # Here, as it needs the projects

    if not chars:
        return 0
    ratio = calibration.chars_per_token(model, tracker.current().project).chars_per_token
    return math.ceil(chars / ratio)


def _thinking_tokens(blocks, model: str) -> int:
    """Estimated thinking output of the blocks received so far: visible thinking text by its
    length, a flat allowance for each block whose text is withheld."""
    chars = blocks_without_text = 0
    for block in blocks:
        kind = getattr(block, "type", None)
        if kind == "thinking":
            thinking = getattr(block, "thinking", "") or ""
            chars += len(thinking)
            blocks_without_text += not thinking
        elif kind == "redacted_thinking":
            blocks_without_text += 1
    return _tokens(chars, model) + blocks_without_text * OMITTED_THINKING_TOKENS


def _text(blocks) -> str:
    return "".join(getattr(b, "text", "") for b in blocks)


def _report_partial(stream, model: str, text: str | None = None) -> None:
    """Usage of a stream that aborted or failed mid-way. Input and cache tokens come from the
    message snapshot; output tokens are only counted at the end, so they are estimated from
    the text and thinking received so far (see _thinking_tokens)."""
    try:
        snapshot = stream.current_message_snapshot
    except Exception:  # no message_start yet: nothing was billed
        return
    model = getattr(snapshot, "model", None) or model
    try:
        attempts = _partial_attempts(snapshot, model, text)
    except Exception:  # As in report_usage: never breaks the call, nor hides its error
        log.exception("Estimating the usage of an aborted answer failed")
        attempts = [(model, snapshot.usage)]  # At least the prompt
    *declined, (name, usage) = attempts
    report_usage(name, usage, stop_reason=ABORTED)
    for name, usage in declined:
        _report_attempt(name, usage)


def _partial_attempts(snapshot, model: str, text: str | None) -> list[tuple[str, dict]]:
    """Model and usage of the billed attempts of an answer that did not end, the last one always.
    The attempts are listed only at its end, so those before a `fallback` block are estimated:
    each read the same prompt, and what the models before it had written."""
    blocks = getattr(snapshot, "content", None) or []
    handovers, own = [], [[]]
    for block in blocks:
        if getattr(block, "type", None) == "fallback":
            handovers.append(block)
            own.append([])
        else:
            own[-1].append(block)
    prompt = tracker.usage_dict(snapshot.usage)
    found, before = [], ""
    for handover, written in zip(handovers, own, strict=False):
        name = handover.from_.model
        output = _tokens(len(_text(written)), name) + _thinking_tokens(written, name)
        if _is_billed(output, handover):
            read = prompt["input_tokens"] + _tokens(len(before), name)
            found.append((name, prompt | {"input_tokens": read, "output_tokens": output}))
        before += _text(written)
    answer = _text(own[-1]) if text is None else text[len(before) :]
    estimate = _tokens(len(answer), model) + _thinking_tokens(own[-1], model)
    read = prompt["input_tokens"] + _tokens(len(before), model)
    output = max(prompt["output_tokens"], estimate)
    return [*found, (model, prompt | {"input_tokens": read, "output_tokens": output})]
