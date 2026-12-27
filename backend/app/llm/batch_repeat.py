"""A refused part of a batch is asked once more as a direct call: only that has the server-side
fallback, the Batch API rejects it.

Direct calls can take minutes, so a poll never makes them: it starts a background thread, and
until that is done every poll reports the batch as still in progress. The feature then takes over
all results in one short step, as without refused parts. A server job (jobs/runner.py) already
runs in the background: it passes `asking` and the repeats run in its own thread, with `asking()`
before each, which may raise to stop.

A part is claimed in `global.db` before its call, so it is never asked twice, also after a
restart. The answer is kept there until the feature has stored it (`llm.batch_done`). Only an
error that passes (`TEMPORARY`) gives the claim back, `MAX_TRIES` times in all; after any other
one the part stays refused.

The request is rebuilt by the feature (`rebuild`) and sent only if it is the one of the batch:
if the text or a setting changed since, the part stays refused."""

import json
import logging
import re
from collections.abc import Callable
from contextvars import copy_context
from typing import Any

from app.busy import Busy
from app.costs import tracker
from app.errors import AppError
from app.jobs import threads
from app.llm import batch_calls, profiles

log = logging.getLogger(__name__)

REFUSED = "llm.refused"
TEMPORARY = ("llm.rate_limited", "llm.overloaded", "llm.connection_error")
MAX_TRIES = 3
# Models the API offers no server-side fallback for: the repeat goes to the next stronger role
WITHOUT_FALLBACK = ("claude-haiku-",)

# The request of a custom ID, built anew with `llm.batch_request`; None: do not repeat it
type Rebuild = Callable[[str], dict[str, Any] | None]
type Results = dict[str, dict[str, Any]]

_CHAPTER_ID = re.compile(r"^ch-(\d+)$")

# Batches whose refused parts are being asked again, and what a poll is told while a thread asks
_busy = Busy()
_under_way: dict[str, dict[str, Any]] = {}


def chapter_of(custom_id: str) -> int | None:
    match = _CHAPTER_ID.match(custom_id)
    return int(match[1]) if match else None


def under_way(batch_id: str) -> dict[str, Any] | None:
    """The state of a batch while a thread asks for its refused parts."""
    return _under_way.get(batch_id)


def _in_progress(info: dict[str, Any], repeating: int) -> dict[str, Any]:
    counts = info.get("counts", {})  # A refused part counts as succeeded there
    counts = counts | {"succeeded": counts.get("succeeded", 0) - repeating}
    return {"status": "in_progress", "counts": counts | {"repeating": repeating}}


def settle(
    batch_id: str, info: dict[str, Any], rebuild: Rebuild, asking: Callable[[], None] | None
) -> dict[str, Any]:
    """The state of an ended batch: with the answers of the repeats among its results, or still
    in progress while there are parts to be asked."""
    results: Results = info["results"]
    refused = [cid for cid, result in results.items() if result.get("error") == REFUSED]
    if not refused:
        return info
    if not _busy.claim(batch_id):
        return _in_progress(info, len(refused))
    handed_over = False
    try:
        answered, due = _state(batch_id, results, refused, rebuild)
        if due and asking is not None:
            _ask_all(batch_id, due, rebuild, asking)
            answered, due = _state(batch_id, results, refused, rebuild)
        elif due:
            context = copy_context()  # Books the calls like this poll's

            def work() -> None:
                try:
                    context.run(_ask_all, batch_id, due, rebuild)
                finally:
                    _under_way.pop(batch_id, None)
                    _busy.release(batch_id)

            _under_way[batch_id] = _in_progress(info, len(due))
            threads.spawn(work, name="batch-repeat")
            handed_over = True
        return _in_progress(info, len(due)) if due else {**info, "results": answered}
    finally:
        if not handed_over:
            _under_way.pop(batch_id, None)
            _busy.release(batch_id)


def _state(
    batch_id: str, results: Results, refused: list[str], rebuild: Rebuild
) -> tuple[Results, list[str]]:
    """`results` as far as they are settled, and the parts still to be asked."""
    answered, due = dict(results), []
    for custom_id in refused:
        text = batch_calls.repeat_state(batch_id, custom_id).text
        if text is not None:
            answered[custom_id] = {"ok": True, "text": text}
        elif _due(batch_id, custom_id, rebuild) is not None:
            due.append(custom_id)
    if due:
        try:
            tracker.check_budget()
        except AppError as exc:  # Unclaimed: with a higher budget a later poll may ask
            failed = {"ok": False, "error": exc.detail["code"], "params": exc.detail["params"]}
            return answered | dict.fromkeys(due, failed), []
    return answered, due


def _due(batch_id: str, custom_id: str, rebuild: Rebuild) -> dict[str, Any] | None:
    """The request to repeat, or None if the part is not to be asked (again)."""
    state = batch_calls.repeat_state(batch_id, custom_id)
    if state.request_hash is None or state.started is not None or state.tries >= MAX_TRIES:
        return None
    try:
        request = rebuild(custom_id)
    except Exception:  # E.g. its chapter is gone: the part stays refused
        log.info("Part %s of batch %s cannot be built again", custom_id, batch_id, exc_info=True)
        return None
    if request and batch_calls.request_hash(request["params"]) == state.request_hash:
        return request
    return None


def _ask_all(
    batch_id: str, due: list[str], rebuild: Rebuild, asking: Callable[[], None] | None = None
) -> None:
    for custom_id in due:
        if asking is not None:
            asking()
        request = _due(batch_id, custom_id, rebuild)  # Earlier repeats took their time
        if request is None:
            continue
        try:
            _ask(batch_id, custom_id, request)
        except Exception:  # The part stays refused; the other parts are not affected
            log.warning("Repeating %s of %s failed", custom_id, batch_id, exc_info=True)


def _ask(batch_id: str, custom_id: str, request: dict[str, Any]) -> None:
    from app.llm import client

    tracker.check_budget()  # Before the claim, see _state
    if not batch_calls.claim_repeat(batch_id, custom_id):
        return
    args, profile = dict(request["args"]), request["profile"]
    if profile and args["model"].startswith(WITHOUT_FALLBACK):
        args["model"] = profiles.stronger_model(profile, args["model"]) or args["model"]
    number = chapter_of(custom_id)
    changes = {} if number is None else {"chapter": number}
    try:
        with tracker.usage_context(**changes):
            text = client._ask(**args, profile=profile)
    except AppError as exc:
        if exc.detail["code"] in TEMPORARY:
            batch_calls.give_back(batch_id, custom_id)
        raise
    if args["schema"] is not None:
        json.loads(text)  # Raises: no answer to hand out
    if text.strip():
        batch_calls.store_repeat(batch_id, custom_id, text)
