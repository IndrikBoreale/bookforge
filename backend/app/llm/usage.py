"""Usage reporting of LLM calls, including the estimate for streams that end early."""

import logging
from typing import Any

from app.costs import tracker

log = logging.getLogger(__name__)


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
