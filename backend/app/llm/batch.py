"""Batch API (half price, asynchronous: whole-book translation, "Propose all")."""

import re
from collections.abc import Callable
from typing import Any

from app.config import get_settings
from app.costs import tracker
from app.errors import AppError
from app.llm.blocks import System
from app.llm.request import Effort, _check_key, _client, _request, _translate_errors
from app.llm.usage import report_usage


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
) -> dict[str, Any]:
    """One request for the Batch API. Without betas/fallbacks: the Batch API rejects them.
    prefix: as for complete(); the Batch API reads cached prefixes too."""
    params = _request(
        system=system,
        prompt=prompt,
        model=model or get_settings().bookforge_model_writer,
        max_tokens=max_tokens,
        effort=effort,
        schema=schema,
        prefix=prefix,
    )
    params.pop("betas")
    params.pop("fallbacks")
    return {"custom_id": custom_id, "params": params}


def anthropic_batch_submit(requests: list[dict[str, Any]]) -> str:
    client = _client()
    model = requests[0]["params"]["model"] if requests else ""
    with _translate_errors(model):
        return client.messages.batches.create(requests=requests).id


def anthropic_batch_poll(batch_id: str) -> dict[str, Any]:
    """Status of a batch. When finished, also the results per custom_id:
    {"ok": True, "text": ...} or {"ok": False, "error": message-key}."""
    client = _client()
    with _translate_errors(""):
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
        if info["status"] != "ended":
            return info
        results: dict[str, dict[str, Any]] = {}
        for item in client.messages.batches.results(batch_id):
            result = item.result
            if result.type == "succeeded":
                message = result.message
                if message.stop_reason == "refusal":
                    entry = {"ok": False, "error": "llm.refused"}
                elif message.stop_reason == "max_tokens":
                    entry = {"ok": False, "error": "llm.too_long"}
                else:
                    text = "".join(b.text for b in message.content if b.type == "text")
                    entry = {"ok": True, "text": text}
                # Billed in every case, so the usage travels along for cost tracking.
                entry["model"] = message.model
                entry["usage"] = tracker.usage_dict(message.usage)
                results[item.custom_id] = entry
            else:
                # i18n-codes: batch.errored batch.canceled batch.expired
                results[item.custom_id] = {"ok": False, "error": f"batch.{result.type}"}
        info["results"] = results
        return info


_batch_submit: Callable[[list[dict[str, Any]]], str] = anthropic_batch_submit
_batch_poll: Callable[[str], dict[str, Any]] = anthropic_batch_poll


def set_batch(submit: Callable[..., str], poll: Callable[..., dict[str, Any]]) -> None:
    """For tests: replace the Batch API."""
    global _batch_submit, _batch_poll
    _batch_submit, _batch_poll = submit, poll


def batch_submit(requests: list[dict[str, Any]]) -> str:
    _check_key(_batch_submit is anthropic_batch_submit)
    return _batch_submit(requests)


_CHAPTER_ID = re.compile(r"^ch-(\d+)$")


def batch_poll(batch_id: str) -> dict[str, Any]:
    """Results are fetched once when the batch has ended; their usage is recorded then."""
    if _batch_poll is anthropic_batch_poll and not get_settings().api_key_configured:
        raise AppError(400, "llm.no_api_key")
    info = _batch_poll(batch_id)
    for custom_id, result in (info.get("results") or {}).items():
        if result.get("usage"):
            match = _CHAPTER_ID.match(custom_id)
            report_usage(
                result.get("model") or "",
                result["usage"],
                batch=True,
                chapter=int(match[1]) if match else None,
            )
    return info
