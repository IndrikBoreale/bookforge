"""Usage reporting of LLM calls, including the estimate for streams that end early."""

import logging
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


def _report_message(message, model: str) -> None:
    report_usage(
        getattr(message, "model", None) or model, message.usage, stop_reason=message.stop_reason
    )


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
    report_usage(getattr(snapshot, "model", None) or model, usage, stop_reason=ABORTED)
