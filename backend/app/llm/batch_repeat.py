"""A refused part of a batch is asked once more as a direct call: only that has the server-side
fallback, the Batch API rejects it.

Exactly once per part: a poll of the same batch that arrives meanwhile is told to wait (`sole`),
and the repeat is claimed in `global.db` before the call, so no later poll, also after a
restart, starts a second one. Its answer is kept there and handed out again. A repeat that
fails in any way, or was cut off, leaves the part refused as before.

The request is rebuilt by the feature (`rebuild`) and sent only if it is the one of the batch:
if the text or a setting changed since, the part stays refused."""

import logging
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from app.costs import tracker
from app.errors import AppError
from app.llm import batch_calls

log = logging.getLogger(__name__)

REFUSED = "llm.refused"

# The request of a custom ID, built anew with `llm.batch_request`; None: do not repeat it
type Rebuild = Callable[[str], dict[str, Any] | None]

_CHAPTER_ID = re.compile(r"^ch-(\d+)$")

_busy: set[str] = set()
_lock = threading.Lock()


def chapter_of(custom_id: str) -> int | None:
    match = _CHAPTER_ID.match(custom_id)
    return int(match[1]) if match else None


@contextmanager
def sole(batch_id: str) -> Iterator[bool]:
    """Yields whether no other thread is taking over the results of this batch."""
    with _lock:
        mine = batch_id not in _busy
        _busy.add(batch_id)
    try:
        yield mine
    finally:
        if mine:
            with _lock:
                _busy.discard(batch_id)


def repeat_refused(batch_id: str, results: dict[str, dict], rebuild: Rebuild) -> dict[str, dict]:
    """`results` with every refused part replaced by the answer of its repeat, if there is one."""
    answered = dict(results)
    for custom_id, result in results.items():
        if result.get("error") != REFUSED:
            continue
        try:
            answered[custom_id] = _repeat(batch_id, custom_id, rebuild) or result
        except Exception:  # The part stays refused; the other parts are not affected
            log.exception("Repeating %s of batch %s failed", custom_id, batch_id)
    return answered


def _repeat(batch_id: str, custom_id: str, rebuild: Rebuild) -> dict | None:
    """The outcome of the repeat, or None if the part stays refused."""
    sent, started, text = batch_calls.repeat_state(batch_id, custom_id)
    if text is not None:
        return {"ok": True, "text": text}
    if sent is None or started is not None:
        return None
    request = rebuild(custom_id)
    if request is None or batch_calls.request_hash(request["params"]) != sent:
        return None
    try:
        tracker.check_budget()  # Before the claim: with a higher budget a later poll may try
    except AppError as exc:
        return {"ok": False, "error": exc.detail["code"], "params": exc.detail["params"]}
    if not batch_calls.claim_repeat(batch_id, custom_id):
        return None
    from app.llm import client

    number = chapter_of(custom_id)
    changes = {} if number is None else {"chapter": number}
    with tracker.usage_context(**changes):
        text = client._ask(**request["args"], profile=request["profile"])
    if not text.strip():
        return None
    batch_calls.store_repeat(batch_id, custom_id, text)
    return {"ok": True, "text": text}
