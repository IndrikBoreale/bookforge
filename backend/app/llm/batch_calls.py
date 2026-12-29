"""What the requests of a submitted batch were: call profile, effort and prompt length per
custom ID. The results arrive up to a day later without it, maybe after a restart, so it is
kept in `global.db`, with a hash of each request, whether its usage is booked and the state of
its repeat after a refusal (batch_repeat.py). A failure here never breaks the batch itself."""

import hashlib
import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.clock import now_iso
from app.costs.tracker import CallInfo
from app.db import connect
from app.errors import AppError

log = logging.getLogger(__name__)

# The API keeps the results of a batch for 29 days
KEPT = timedelta(days=29)
KEEP = timedelta(days=30)
LOST = ("batch.unknown", "batch.no_results")


def is_lost(exc: AppError) -> bool:
    """A poll failed because the API does not show the batch (deleted, or of another workspace than
    the API key's) or has no results of it any more. Only with the API key of its workspace can
    the first one be asked for again."""
    return exc.detail["code"] in LOST


def _prompt_chars(params: dict[str, Any]) -> int:
    content = params["messages"][0]["content"]
    blocks = [*params["system"], *([] if isinstance(content, str) else content)]
    chars = sum(len(block["text"]) for block in blocks)
    return chars + (len(content) if isinstance(content, str) else 0)


def _hash(params: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()


def _unmarked(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _unmarked(v) for k, v in value.items() if k != "cache_control"}
    return [_unmarked(v) for v in value] if isinstance(value, list) else value


def request_hash(params: dict[str, Any]) -> str:
    """Without the cache markers: they follow the measured characters per token, which may change
    while the batch is out, and never change the answer."""
    return _hash(_unmarked(params))


def same_request(sent: str | None, params: dict[str, Any]) -> bool:
    """Whether `sent` is the hash of this request; older versions hashed the markers too."""
    return sent is not None and sent in (request_hash(params), _hash(params))


def _prune(conn: sqlite3.Connection) -> None:
    before = (datetime.now(UTC) - KEEP).isoformat()
    conn.execute("DELETE FROM llm_batch_calls WHERE created_at < ?", (before,))


def remember(batch_id: str, requests: list[dict[str, Any]]) -> None:
    """`requests` as built by `batch_request`, so with their profile."""
    try:
        now = now_iso()
        rows = [
            (
                batch_id,
                request["custom_id"],
                request.get("profile"),
                request["params"]["output_config"]["effort"],
                _prompt_chars(request["params"]),
                now,
                request_hash(request["params"]),
            )
            for request in requests
        ]
        with connect() as conn:
            _prune(conn)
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


def sent_hashes(batch_id: str) -> dict[str, str]:
    """The hash of each request as sent; empty for a batch from before they were recorded."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT custom_id, request_hash FROM llm_batch_calls"
            " WHERE batch_id = ? AND request_hash IS NOT NULL",
            (batch_id,),
        ).fetchall()
    return {row["custom_id"]: row["request_hash"] for row in rows}


def book_once(conn: sqlite3.Connection, batch_id: str, custom_id: str) -> bool:
    """Whether the usage of this request is still to be booked, in the transaction that books it.
    Always for a request that was not remembered."""
    key = (batch_id, custom_id)
    marked = conn.execute(
        "UPDATE llm_batch_calls SET booked_at = ?"
        " WHERE batch_id = ? AND custom_id = ? AND booked_at IS NULL",
        (now_iso(), *key),
    )
    sql = "SELECT 1 FROM llm_batch_calls WHERE batch_id = ? AND custom_id = ?"
    return marked.rowcount == 1 or conn.execute(sql, key).fetchone() is None


@dataclass(frozen=True)
class Repeat:
    request_hash: str | None = None  # Of the request as sent; None if it was not remembered
    started: str | None = None
    tries: int = 0
    text: str | None = None  # The answer


def repeat_state(batch_id: str, custom_id: str) -> Repeat:
    with connect() as conn:
        row = conn.execute(
            "SELECT request_hash, repeat_at, repeat_tries, repeat_text FROM llm_batch_calls"
            " WHERE batch_id = ? AND custom_id = ?",
            (batch_id, custom_id),
        ).fetchone()
    return Repeat(*row) if row else Repeat()


def _change(changes: str, batch_id: str, custom_id: str, *values: str) -> bool:
    sql = f"UPDATE llm_batch_calls SET {changes} AND batch_id = ? AND custom_id = ?"
    with connect() as conn:
        return conn.execute(sql, (*values, batch_id, custom_id)).rowcount == 1


def claim_repeat(batch_id: str, custom_id: str) -> bool:
    """True for the one caller that may repeat this request."""
    changes = "repeat_at = ?, repeat_tries = repeat_tries + 1 WHERE repeat_at IS NULL"
    return _change(changes, batch_id, custom_id, now_iso())


def give_back(batch_id: str, custom_id: str) -> None:
    """Nothing was answered: the request may be repeated again."""
    _change("repeat_at = NULL WHERE repeat_text IS NULL", batch_id, custom_id)


def store_repeat(batch_id: str, custom_id: str, text: str) -> None:
    _change("repeat_text = ? WHERE repeat_text IS NULL", batch_id, custom_id, text)


def reopen(batch_id: str) -> None:
    """The author started a new run on this batch: what stayed refused may be asked again."""
    with connect() as conn:
        conn.execute(
            "UPDATE llm_batch_calls SET repeat_at = NULL, repeat_tries = 0"
            " WHERE batch_id = ? AND repeat_text IS NULL",
            (batch_id,),
        )


def forget_answers(batch_id: str) -> None:
    """The feature has stored the results: the answers of the repeats need not stay here, nor
    what was left of old batches."""
    with connect() as conn:
        conn.execute(
            "UPDATE llm_batch_calls SET repeat_text = NULL WHERE batch_id = ?", (batch_id,)
        )
        _prune(conn)
