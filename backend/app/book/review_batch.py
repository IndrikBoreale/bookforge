"""The book review's logic check over the Batch API: half the price, the answer takes from
minutes up to a day. The review job waits for it (`wait` reports progress and stops on
cancel).

The submitted batch is kept in `book_review_batch.json`. A job that was cancelled or cut off
by a restart left it there: the next batch review of the same text polls that batch
instead of paying for a second one. A changed text submits a new batch."""

import hashlib
import json
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from app.errors import AppError
from app.jsonfile import JsonDoc
from app.llm import client as llm
from app.llm import profiles
from app.llm.typed import batch_result
from app.projects import store as projects

CUSTOM_ID = "book-review"
POLL_SECONDS = 30


class Pending(BaseModel):
    batch_id: str
    fingerprint: str


# One file per phase: "" for the single-call review and the synthesis, "_parts" for the
# per-part requests of a long book (review_chunks.py)
_pending = JsonDoc(
    lambda slug, phase="": projects.project_dir(slug) / f"book_review_batch{phase}.json", Pending
)


def findings[M: BaseModel](
    slug: str,
    answer: type[M],
    *,
    system: Any,
    prompt: str,
    schema: dict,
    max_tokens: int,
    wait: Callable[[], None],
) -> M:
    """The answer to the logic check, waiting for the batch with `wait()` between polls."""
    request = {"system": system, "prompt": prompt, "schema": schema, "max_tokens": max_tokens}
    return answers(slug, {CUSTOM_ID: request}, answer, wait=wait)[CUSTOM_ID]


def answers[M: BaseModel](
    slug: str,
    requests: dict[str, dict],
    answer: type[M],
    *,
    wait: Callable[[], None],
    phase: str = "",
    profile: str = "book_review",
    keep: bool = False,
    rebuild: Callable[[str], dict] | None = None,
    errors: dict[str, AppError] | None = None,
) -> dict[str, M]:
    """One batch with a request per custom ID (`system`, `prompt`, `schema`, `max_tokens`),
    answered as `answer`. `keep`: leave the pending file until `forget(slug, phase)`, so a
    run cut off in a later phase reuses this batch. `errors`: a failed result is put there
    and left out instead of raising. A refused one is asked once more as a direct call
    (llm/batch_repeat.py) if `rebuild(custom_id)`, the request as it would be made now, still
    is the one that was sent; without `rebuild`, the request of `requests`."""
    fingerprint = hashlib.sha256(
        json.dumps(requests, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()

    def built(custom_id: str, request: dict) -> dict:
        return llm.batch_request(custom_id, **request, **profiles.kwargs(profile))

    def again(custom_id: str) -> dict:
        return built(custom_id, rebuild(custom_id) if rebuild else requests[custom_id])

    pending = _pending.load(slug, phase)
    if pending is None or pending.fingerprint != fingerprint:
        batch = [built(custom_id, request) for custom_id, request in requests.items()]
        pending = Pending(batch_id=llm.batch_submit(batch), fingerprint=fingerprint)
        _pending.save(slug, phase, pending)
    while (info := llm.batch_poll(pending.batch_id, again))["status"] != "ended":
        wait()
    if not keep:
        forget(slug, phase)
    results = info.get("results") or {}
    answered = {}
    for custom_id in requests:
        try:
            answered[custom_id] = batch_result(results.get(custom_id), answer)
        except AppError as exc:
            if errors is None:
                raise
            errors[custom_id] = exc
    return answered


def forget(slug: str, phase: str = "") -> None:
    _pending.path(slug, phase).unlink(missing_ok=True)
