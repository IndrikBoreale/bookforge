"""Sends the requests of a run: one by one, or in batches at half the price.

The dollar limit is checked before anything is sent, against the most the call or the whole
batch could cost (prices.at_most). A batch that does not fit is split: the next part goes out
once the real cost of the last one is known.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import anthropic

from app.config import get_settings
from evals import prices
from evals.rundir import RunDir
from evals.wire import ERROR, Answer, answer_of

MAX_ATTEMPTS = 2  # per request, for errors of the API
POLL_SECONDS = 30.0
Say = Callable[[str], None]


@dataclass(frozen=True)
class Item:
    """One request. `key` is `<arm>/<case>/<run>`, for the cache suite with the step."""

    key: str
    params: dict[str, Any]
    output: int  # expected output tokens
    batch: bool = False

    @property
    def at_most(self) -> float:
        return prices.at_most(self.params, self.batch)

    @property
    def expected(self) -> float:
        return prices.expected(self.params, self.output, self.batch)


class LimitReached(Exception):
    """The next call or batch could exceed the dollar limit."""

    def __init__(self, spent: float, needed: float, limit: float) -> None:
        super().__init__(
            f"Stopped before the limit: about ${spent:.2f} spent, the next request could cost"
            f" up to ${needed:.2f}, the limit is ${limit:.2f}. Continue with"
            " `resume <folder> --confirm --limit-usd <more>`; nothing is paid twice."
        )


class RunStopped(Exception):
    """Going on makes no sense or needs a decision."""


def real_client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    assert key is not None
    return anthropic.Anthropic(api_key=key.get_secret_value())


def _reason(exc: anthropic.APIError) -> str:
    # Only class and status: an error text may repeat parts of the request
    return f"{type(exc).__name__} {getattr(exc, 'status_code', '')}".strip()


def _give_up(exc: anthropic.APIError) -> bool:
    if isinstance(exc, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
        return True
    return "credit balance" in str(exc).lower()


def _todo(run: RunDir, items: list[Item]) -> list[Item]:
    missing = set(run.missing([i.key for i in items]))
    return [i for i in items if i.key in missing and run.attempts(i.key) < MAX_ATTEMPTS]


# --- One by one ----------------------------------------------------------------------


def _send(client: Any, item: Item) -> tuple[Answer, float | None]:
    """The answer, and what to book if that is not the answer's own cost."""
    began, started = time.monotonic(), False
    try:
        with client.beta.messages.stream(**item.params) as stream:
            started = True
            message = stream.get_final_message()
    except anthropic.APIError as exc:
        if _give_up(exc):
            raise RunStopped(f"The API refused the key or the account: {_reason(exc)}") from None
        # An answer that broke off was billed, but nobody says how much
        return Answer(ERROR, error=_reason(exc)), item.at_most if started else 0.0
    except Exception as exc:
        # A connection that breaks in the middle of a stream is not always an APIError
        if not started:
            raise
        return Answer(ERROR, error=type(exc).__name__), item.at_most
    return answer_of(message, time.monotonic() - began), None


def run_direct(run: RunDir, items: list[Item], limit: float, client: Any, say: Say) -> None:
    for number, item in enumerate(items, 1):
        while _todo(run, [item]):
            if run.spent() + item.at_most > limit:
                raise LimitReached(run.spent(), item.at_most, limit)
            ref = f"{item.key}#{run.attempts(item.key) + 1}"
            run.note("start", ref=ref, keys=[item.key], at_most=item.at_most)
            try:
                answer, booked = _send(client, item)
            except RunStopped:
                run.note("end", ref=ref, cost=0.0)
                raise
            answer.cost = prices.used(item.params["model"], answer.usage, batch=False)
            run.save(item.key, answer)
            run.note("end", ref=ref, cost=answer.cost if booked is None else booked)
            say(f"{number}/{len(items)} {item.key}: {answer.status}, ${answer.cost:.4f}")


# --- Batches -------------------------------------------------------------------------


def next_part(items: list[Item], budget: float) -> list[Item]:
    """As many items from the front as fit into `budget` even at their most."""
    part, total = [], 0.0
    for item in items:
        total += item.at_most
        if total > budget:
            break
        part.append(item)
    return part


def parts_needed(items: list[Item], limit: float) -> int | None:
    """In how many batches a run is expected to go through; None if the limit stops it."""
    left, spent, parts = items, 0.0, 0
    while left:
        part = next_part(left, limit - spent)
        if not part:
            return None
        spent += sum(i.expected for i in part)
        left, parts = left[len(part) :], parts + 1
    return parts


def _batch_request(custom_id: str, params: dict[str, Any]) -> dict[str, Any]:
    # The Batch API takes no beta fields
    return {"custom_id": custom_id, "params": {k: v for k, v in params.items() if k != "betas"}}


def _submit(run: RunDir, part: list[Item], client: Any, say: Say) -> None:
    number = sum(1 for r in run.events if r["event"] == "start") + 1
    ref = f"batch-{number}"
    ids = {f"e{run.meta['id']}-b{number}-{n}": item for n, item in enumerate(part)}
    most = sum(i.at_most for i in part)
    run.note(
        "start",
        ref=ref,
        batch=True,
        at_most=most,
        keys=[i.key for i in part],
        ids={custom_id: item.key for custom_id, item in ids.items()},
    )
    requests = [_batch_request(custom_id, item.params) for custom_id, item in ids.items()]
    try:
        # No retry by the SDK: a repeated request could create, and bill, a second batch
        batch = client.with_options(max_retries=0).messages.batches.create(requests=requests)
    except anthropic.APIStatusError as exc:
        if exc.status_code < 500:
            run.note("end", ref=ref, cost=0.0)
            raise RunStopped(f"The batch was not accepted: {_reason(exc)}") from None
        raise RunStopped(LOST.format(reason=_reason(exc))) from None
    except anthropic.APIConnectionError as exc:
        raise RunStopped(LOST.format(reason=_reason(exc))) from None
    run.note("batch-id", ref=ref, id=batch.id)
    say(f"Sent batch {batch.id} with {len(part)} requests (at most ${most:.2f}).")


LOST = (
    "It is unknown whether the last batch was created ({reason}). Look at the batches in the"
    " Claude Console, then `resume <folder> --confirm --batch-id <id>`, or `--batch-id none`"
    " if there is no such batch."
)


def adopt(run: RunDir, batch_id: str) -> None:
    """The owner's answer to LOST."""
    lost = run.open_batch()
    if lost is None or lost["id"] is not None:
        raise RunStopped("This run has no batch with an unknown ID.")
    if batch_id == "none":
        run.note("end", ref=lost["ref"], cost=0.0)
    else:
        run.note("batch-id", ref=lost["ref"], id=batch_id)


def _collect(run: RunDir, batch: dict[str, Any], models: dict[str, str], client: Any) -> None:
    cost, seen = 0.0, 0
    for row in client.messages.batches.results(batch["id"]):
        key = batch["ids"].get(row.custom_id)
        if key is None:
            raise RunStopped(f"Batch {batch['id']} does not belong to this run.")
        seen += 1
        if row.result.type == "succeeded":
            answer = answer_of(row.result.message)
            answer.cost = prices.used(models[key], answer.usage, batch=True)
        else:
            answer = Answer(ERROR, error=f"batch {row.result.type}")
        cost += answer.cost
        run.save(key, answer)
    run.note("end", ref=batch["ref"], cost=cost, answers=seen)


def _wait(batch_id: str, client: Any, say: Say, sleep: Callable[[float], None]) -> None:
    said = ""
    while True:
        batch = client.messages.batches.retrieve(batch_id)
        if batch.processing_status == "ended":
            return
        state = f"Batch {batch_id}: {batch.request_counts.processing} still running."
        if state != said:
            say(f"{state} Ctrl+C is safe, `resume` goes on.")
            said = state
        sleep(POLL_SECONDS)


def run_batches(
    run: RunDir,
    items: list[Item],
    limit: float,
    client: Any,
    say: Say,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    models = {i.key: i.params["model"] for i in items}
    while True:
        batch = run.open_batch()
        if batch is not None:
            if batch["id"] is None:
                raise RunStopped(LOST.format(reason="interrupted while sending"))
            try:
                _wait(batch["id"], client, say, sleep)
                _collect(run, batch, models, client)
            except anthropic.APIError as exc:
                raise RunStopped(
                    f"Batch {batch['id']} could not be read: {_reason(exc)}. `resume` tries again."
                ) from None
            say(f"Batch done, about ${run.spent():.2f} spent so far.")
            continue
        todo = _todo(run, items)
        if not todo:
            return
        part = next_part(todo, limit - run.spent())
        if not part:
            raise LimitReached(run.spent(), todo[0].at_most, limit)
        _submit(run, part, client, say)
