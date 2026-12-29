"""The book review's logic check over the Batch API: half the price, the answer takes from
minutes up to a day. The review job waits for it (`wait` reports progress and stops on
cancel).

The submitted batch is kept in `book_review_batch.json` until its results are stored (`done`). A
job that was cancelled, cut off by a restart or stopped by the budget left it there: the next
batch review of the same text goes on with it instead of paying for a second one. A changed text
submits a new batch."""

import hashlib
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TypedDict

from pydantic import BaseModel

from app.errors import AppError
from app.jsonfile import JsonDoc
from app.llm import batch_calls, profiles
from app.llm import client as llm
from app.llm.typed import batch_result
from app.projects import store as projects

CUSTOM_ID = "book-review"
POLL_SECONDS = 30


class Pending(BaseModel):
    batch_id: str
    fingerprint: str
    submitted_at: datetime | None = None  # Missing in files of older versions


# One file per phase: "" for the single-call review and the synthesis, "_parts" for the
# per-part requests of a long book (review_chunks.py)
_pending = JsonDoc(
    lambda slug, phase="": projects.project_dir(slug) / f"book_review_batch{phase}.json", Pending
)


# Results the next run of the same batch asks for directly; any other failure needs a new batch
ASKED_AGAIN = ("llm.refused", "costs.budget_exceeded")


class Waiting(TypedDict):
    """What a run does while its batch is out. `wait` is called between polls, `asking` before
    each refused request that is asked again (llm/batch_repeat.py): both raise to stop a cancelled
    run. `unchanged`: whether the text of a custom ID still is the one that was sent."""

    wait: Callable[[], None]
    asking: Callable[[], None]
    unchanged: Callable[[str], bool]


def waiting(
    step: Callable[[str, int], None], unchanged: Callable[[str], bool], phase: str = "batch"
) -> Waiting:
    """Reports `phase`, or "repeat" while refused requests are asked again, with `step`."""

    def wait() -> None:
        step(phase, 0)
        time.sleep(POLL_SECONDS)

    return {"wait": wait, "asking": lambda: step("repeat", 0), "unchanged": unchanged}


def findings[M: BaseModel](
    slug: str,
    answer: type[M],
    batch: Waiting,
    *,
    system: Any,
    prompt: str,
    schema: dict,
    max_tokens: int,
) -> M:
    """The answer to the logic check."""
    request = {"system": system, "prompt": prompt, "schema": schema, "max_tokens": max_tokens}
    return answers(slug, {CUSTOM_ID: request}, answer, batch)[CUSTOM_ID]


def answers[M: BaseModel](
    slug: str,
    requests: dict[str, dict],
    answer: type[M],
    batch: Waiting,
    *,
    phase: str = "",
    profile: str = "book_review",
    errors: dict[str, AppError] | None = None,
) -> dict[str, M]:
    """One batch with a request per custom ID (`system`, `prompt`, `schema`, `max_tokens`),
    answered as `answer`. The batch stays pending: call `done` once the results are stored.
    `errors`: a failed result is put there and left out instead of raising."""

    def again(custom_id: str) -> dict | None:
        unchanged = batch["unchanged"](custom_id)
        return _built(custom_id, requests[custom_id], profile) if unchanged else None

    sent = [_built(custom_id, request, profile) for custom_id, request in requests.items()]
    fingerprint = _fingerprint(requests)

    def poll(pending: Pending) -> dict[str, Any]:
        return llm.batch_poll(pending.batch_id, again, batch["asking"])

    info, pending = None, _pending.load(slug, phase)
    if pending is not None and _holds(pending, sent, fingerprint):
        batch_calls.reopen(pending.batch_id)
        try:
            info = poll(pending)
        except AppError as exc:
            if not batch_calls.is_lost(exc):
                raise
            _pending.path(slug, phase).unlink(missing_ok=True)
    if info is None:
        now = datetime.now(UTC)
        batch_id = llm.batch_submit(sent)
        pending = Pending(batch_id=batch_id, fingerprint=fingerprint, submitted_at=now)
        _pending.save(slug, phase, pending)
        info = poll(pending)
    while info["status"] != "ended":
        batch["wait"]()
        info = poll(pending)
    results = info.get("results") or {}
    answered, failed = {}, {}
    for custom_id in requests:
        try:
            answered[custom_id] = batch_result(results.get(custom_id), answer)
        except AppError as exc:
            failed[custom_id] = exc
    if errors is not None:
        errors.update(failed)
    elif failed:
        done(slug, phase, failed)
        raise next(iter(failed.values()))
    return answered


def _built(custom_id: str, request: dict, profile: str) -> dict:
    return llm.batch_request(custom_id, **request, **profiles.kwargs(profile))


def _fingerprint(requests: dict[str, dict]) -> str:
    text = json.dumps(requests, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def waits_for(slug: str, requests: dict[str, dict], phase: str = "") -> bool:
    """Whether a batch of the whole-book review with exactly these requests is still kept."""
    pending = _pending.load(slug, phase)
    if pending is None:
        return False
    sent = [_built(custom_id, request, "book_review") for custom_id, request in requests.items()]
    return _holds(pending, sent, _fingerprint(requests))


def _holds(pending: Pending, requests: list[dict], fingerprint: str) -> bool:
    """Whether the pending batch has all these requests, exactly as they would be sent now."""
    sent = batch_calls.sent_hashes(pending.batch_id)
    if not sent:  # Submitted before the requests were remembered
        return pending.fingerprint == fingerprint
    return all(batch_calls.same_request(sent.get(r["custom_id"]), r["params"]) for r in requests)


def done(slug: str, phase: str = "", failed: dict[str, AppError] | None = None) -> None:
    """The results are stored: the next run submits a new batch. If all that `failed` can still
    be asked directly, it goes on with this one instead, so nothing is paid twice. Asking takes
    the record of what was sent (llm/batch_calls.py)."""
    codes = {exc.detail["code"] for exc in (failed or {}).values()}
    pending = _pending.load(slug, phase)
    if pending is None:
        return
    if codes and codes <= set(ASKED_AGAIN) and batch_calls.sent_hashes(pending.batch_id):
        return
    _pending.path(slug, phase).unlink(missing_ok=True)
    llm.batch_done(pending.batch_id)
