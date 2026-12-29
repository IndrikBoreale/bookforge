"""Batch API (half price, asynchronous: whole-book translation, "Propose all")."""

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from app.config import get_settings
from app.costs import tracker
from app.costs.tracker import CallInfo
from app.errors import AppError
from app.llm import batch_calls, batch_repeat
from app.llm.blocks import System
from app.llm.request import (
    Effort,
    _check_key,
    _client,
    _request,
    _translate_errors,
    status_error,
    stop_error,
)
from app.llm.usage import ABORTED, report_usage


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
    profile: str | None = None,
) -> dict[str, Any]:
    """One request for the Batch API. Without betas/fallbacks: the Batch API rejects them.
    prefix: as for complete(); the Batch API reads cached prefixes too.
    profile: as for complete(); it travels next to the request, `batch_submit` takes it out.
    So does `args`, the same call as a direct one, for the repeat of a refused part."""
    args = {
        "system": system,
        "prompt": prompt,
        "model": model or get_settings().bookforge_model_writer,
        "max_tokens": max_tokens,
        "effort": effort,
        "schema": schema,
        "prefix": prefix,
    }
    params = _request(**args)
    params.pop("betas")
    params.pop("fallbacks")
    return {"custom_id": custom_id, "params": params, "profile": profile, "args": args}


def anthropic_batch_submit(requests: list[dict[str, Any]]) -> str:
    client = _client()
    model = requests[0]["params"]["model"] if requests else ""
    with _translate_errors(model):
        return client.messages.batches.create(requests=requests).id


@contextmanager
def _reading():
    """Only the API itself may say that a batch does not exist: a 404 can also come from a proxy.
    While the results are read, the SDK passes on the errors of its HTTP library (#568). They are
    mapped only here: a direct call that breaks off is billed and must not look as if it may be
    repeated (batch_repeat.TEMPORARY)."""
    import anthropic
    import httpx

    try:
        yield
    except anthropic.NotFoundError as exc:
        if exc.type == "not_found_error":
            raise AppError(400, "batch.unknown") from None
        raise status_error(exc.status_code, str(exc)) from None
    except httpx.TransportError:
        raise AppError(502, "llm.connection_error") from None


def anthropic_batch_poll(batch_id: str) -> dict[str, Any]:
    """Status of a batch. When finished, also the results per custom_id:
    {"ok": True, "text": ...} or {"ok": False, "error": message-key}.
    Raises `batch.unknown` or `batch.no_results` if they are lost (batch_calls.is_lost)."""
    client = _client()
    with _translate_errors(""), _reading():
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
        if info["status"] == "ended" and not batch.results_url:
            if batch.archived_at or datetime.now(UTC) - batch.created_at > batch_calls.KEPT:
                raise AppError(400, "batch.no_results")
            info["status"] = "in_progress"  # They are not there yet
        if info["status"] != "ended":
            return info
        results: dict[str, dict[str, Any]] = {}
        for item in client.messages.batches.results(batch_id):
            result = item.result
            if result.type == "succeeded":
                message = result.message
                if error := stop_error(message.stop_reason):
                    entry = {"ok": False, "error": error.detail["code"]}
                else:
                    text = "".join(b.text for b in message.content if b.type == "text")
                    entry = {"ok": True, "text": text}
                # Billed in every case, so the usage travels along for cost tracking.
                entry["model"] = message.model
                entry["usage"] = tracker.usage_dict(message.usage)
                entry["stop_reason"] = message.stop_reason or ABORTED
                results[item.custom_id] = entry
            else:
                # i18n-codes: batch.errored batch.canceled batch.expired
                results[item.custom_id] = {"ok": False, "error": f"batch.{result.type}"}
        info["results"] = results
        if batch.ended_at is not None:
            taken = batch.ended_at - batch.created_at
            info["duration_ms"] = round(taken.total_seconds() * 1000)
        return info


_batch_submit: Callable[[list[dict[str, Any]]], str] = anthropic_batch_submit
_batch_poll: Callable[[str], dict[str, Any]] = anthropic_batch_poll


def set_batch(submit: Callable[..., str], poll: Callable[..., dict[str, Any]]) -> None:
    """For tests: replace the Batch API."""
    global _batch_submit, _batch_poll
    _batch_submit, _batch_poll = submit, poll


def batch_submit(requests: list[dict[str, Any]]) -> str:
    _check_key(_batch_submit is anthropic_batch_submit)
    batch_id = _batch_submit(
        [{"custom_id": r["custom_id"], "params": r["params"]} for r in requests]
    )
    batch_calls.remember(batch_id, requests)
    return batch_id


def batch_ask(batch_id: str) -> dict[str, Any]:
    """What the API says about a batch, without booking or repeating anything: whoever takes over
    the results uses `batch_poll`."""
    if _batch_poll is anthropic_batch_poll and not get_settings().api_key_configured:
        raise AppError(400, "llm.no_api_key")
    return _batch_poll(batch_id)


def batch_is_there(batch_id: str) -> bool:
    """Whether the API has a batch that it had lost (batch_calls.is_lost), e.g. as the former API
    key is back. If the API cannot be asked, its error is raised: whoever would pay for a new batch
    does not know yet if that is needed."""
    try:
        batch_ask(batch_id)
    except AppError as exc:
        if batch_calls.is_lost(exc):
            return False
        raise
    return True


def batch_poll(
    batch_id: str,
    rebuild: batch_repeat.Rebuild | None = None,
    asking: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """The results come once the batch has ended; each one's usage is recorded the first time.
    Each one's duration is that of the whole batch: the API has no other.
    `rebuild`: ask a refused part once more as a direct call (batch_repeat.py). That runs in the
    background; until it is done the batch is reported as still in progress, with the number of
    these parts as `repeating` in its counts. `asking`: the caller may wait, so ask right here
    and call `asking()` before each part. Call `batch_done` once the results are stored."""
    if (known := batch_repeat.under_way(batch_id)) is not None:
        return known
    info = batch_ask(batch_id)
    if not info.get("results"):
        return info
    _report_results(batch_id, info)
    if rebuild is None:
        return info
    return batch_repeat.settle(batch_id, info, rebuild, asking)


def batch_done(batch_id: str) -> None:
    """The results are stored: drops the answers kept for them."""
    batch_calls.forget_answers(batch_id)


def _report_results(batch_id: str, info: dict[str, Any]) -> None:
    calls = batch_calls.recall(batch_id)
    for custom_id, result in info["results"].items():
        if result.get("usage"):
            report_usage(
                result.get("model") or "",
                result["usage"],
                batch=True,
                chapter=batch_repeat.chapter_of(custom_id),
                stop_reason=result.get("stop_reason"),
                info=replace(calls.get(custom_id, CallInfo()), duration_ms=info.get("duration_ms")),
                once=lambda conn, cid=custom_id: batch_calls.book_once(conn, batch_id, cid),
            )
