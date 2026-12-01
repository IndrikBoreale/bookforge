"""Shared pieces of the "prompt -> Claude -> JSON -> validate -> store" features.

- valid_items: turn a list from a Claude JSON answer into models, dropping invalid items.
- run_safely: run such a feature as a background task (e.g. after a chapter approval),
  where a failure is logged and must never disturb the request that triggered it.
"""

import logging
from collections.abc import Callable, Iterable

from pydantic import BaseModel

log = logging.getLogger(__name__)


def valid_items[M: BaseModel](raw: Iterable, model: type[M]) -> list[M]:
    """Validate each item against the model; items that don't fit are skipped."""
    items = []
    for item in raw:
        try:
            items.append(model.model_validate(item))
        except ValueError:
            continue
    return items


def error_code(exc: BaseException) -> str:
    """The error code of an AppError (see app/errors.py), "unknown" for anything else."""
    detail = getattr(exc, "detail", None)
    return detail.get("code") if isinstance(detail, dict) else "unknown"


def run_safely(
    task: Callable[[], object],
    failure: str,
    on_error: Callable[[str], object] | None = None,
) -> None:
    """Run task; log failures with the message `failure` instead of raising.

    on_error receives the error code, e.g. to record the failure for the UI."""
    try:
        task()
    except Exception as exc:
        log.exception(failure)
        if on_error is not None:
            on_error(error_code(exc))
