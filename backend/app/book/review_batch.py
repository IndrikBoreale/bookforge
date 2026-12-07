"""The book review's logic check over the Batch API: half the price, the answer takes from
minutes up to a day. The review job waits for it (`wait` reports progress and stops on
cancel).

The submitted batch is kept in `book_review_batch.json`. A job that was cancelled or cut off
by a restart left it there: the next batch review of the same text polls that batch
instead of paying for a second one. A changed text submits a new batch."""

import hashlib
from collections.abc import Callable

from pydantic import BaseModel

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


_pending = JsonDoc(lambda slug: projects.project_dir(slug) / "book_review_batch.json", Pending)


def findings[M: BaseModel](
    slug: str,
    answer: type[M],
    *,
    system: str,
    prompt: str,
    schema: dict,
    max_tokens: int,
    wait: Callable[[], None],
) -> M:
    """The answer to the logic check, waiting for the batch with `wait()` between polls."""
    fingerprint = hashlib.sha256(f"{system}\n{prompt}".encode()).hexdigest()
    pending = _pending.load(slug)
    if pending is None or pending.fingerprint != fingerprint:
        request = llm.batch_request(
            CUSTOM_ID,
            system=system,
            prompt=prompt,
            schema=schema,
            max_tokens=max_tokens,
            **profiles.kwargs("book_review"),
        )
        pending = Pending(batch_id=llm.batch_submit([request]), fingerprint=fingerprint)
        _pending.save(slug, pending)
    while (info := llm.batch_poll(pending.batch_id))["status"] != "ended":
        wait()
    _pending.path(slug).unlink(missing_ok=True)
    return batch_result((info.get("results") or {}).get(CUSTOM_ID), answer)
