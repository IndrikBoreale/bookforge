"""What the requests of a submitted batch were: call profile, effort and prompt length per
custom ID. The results arrive up to a day later without it, maybe after a restart, so it is
kept in `global.db`, with a hash of each request and the state of its one repeat after a refusal
(batch_repeat.py). A failure here never breaks the batch itself."""

import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from app.costs.tracker import CallInfo
from app.db import connect

log = logging.getLogger(__name__)

# The API keeps the results of a batch for 29 days
KEEP = timedelta(days=30)


def _prompt_chars(params: dict[str, Any]) -> int:
    content = params["messages"][0]["content"]
    blocks = [*params["system"], *([] if isinstance(content, str) else content)]
    chars = sum(len(block["text"]) for block in blocks)
    return chars + (len(content) if isinstance(content, str) else 0)


def request_hash(params: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()


def remember(batch_id: str, requests: list[dict[str, Any]]) -> None:
    """`requests` as built by `batch_request`, so with their profile."""
    try:
        now = datetime.now(UTC)
        rows = [
            (
                batch_id,
                request["custom_id"],
                request.get("profile"),
                request["params"]["output_config"]["effort"],
                _prompt_chars(request["params"]),
                now.isoformat(),
                request_hash(request["params"]),
            )
            for request in requests
        ]
        with connect() as conn:
            conn.execute(
                "DELETE FROM llm_batch_calls WHERE created_at < ?", ((now - KEEP).isoformat(),)
            )
            conn.executemany(
                "INSERT OR REPLACE INTO llm_batch_calls"
                " (batch_id, custom_id, profile, effort, prompt_chars, created_at, request_hash)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
    except Exception:  # The batch is submitted and paid for: only its usage rows lose detail
        log.exception("Remembering the calls of batch %s failed", batch_id)


def recall(batch_id: str) -> dict[str, CallInfo]:
    """Per custom ID; empty for a batch submitted before this was recorded."""
    try:
        with connect() as conn:
            rows = conn.execute(
                "SELECT custom_id, profile, effort, prompt_chars FROM llm_batch_calls"
                " WHERE batch_id = ?",
                (batch_id,),
            ).fetchall()
    except Exception:  # As in remember
        log.exception("Reading the calls of batch %s failed", batch_id)
        return {}
    return {
        row["custom_id"]: CallInfo(
            profile=row["profile"], effort=row["effort"], prompt_chars=row["prompt_chars"]
        )
        for row in rows
    }


def repeat_state(batch_id: str, custom_id: str) -> tuple[str | None, str | None, str | None]:
    """(hash of the request as sent, when its repeat started, the repeat's answer); all None
    for a batch that was not remembered."""
    with connect() as conn:
        row = conn.execute(
            "SELECT request_hash, repeat_at, repeat_text FROM llm_batch_calls"
            " WHERE batch_id = ? AND custom_id = ?",
            (batch_id, custom_id),
        ).fetchone()
    return tuple(row) if row else (None, None, None)


def claim_repeat(batch_id: str, custom_id: str) -> bool:
    """True for the one caller that may repeat this request, ever."""
    with connect() as conn:
        cur = conn.execute(
            "UPDATE llm_batch_calls SET repeat_at = ?"
            " WHERE batch_id = ? AND custom_id = ? AND repeat_at IS NULL",
            (datetime.now(UTC).isoformat(), batch_id, custom_id),
        )
    return cur.rowcount == 1


def store_repeat(batch_id: str, custom_id: str, text: str) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE llm_batch_calls SET repeat_text = ? WHERE batch_id = ? AND custom_id = ?",
            (text, batch_id, custom_id),
        )
