"""Sends the requests of a run: one by one, or in batches at half the price.

The dollar limit is checked before anything is sent, against the most the call or the whole
batch could cost (prices.at_most). A batch that does not fit is split: the next part goes out
once the real cost of the last one is known. The SDK itself never repeats a request: every
attempt goes through the limit and is shown.
"""

import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import anthropic

from app.config import get_settings
from evals import prices
from evals.rundir import RunDir
from evals.wire import ERROR, Answer, answer_of

# All three count for one start of the program, so `resume` always begins afresh
MAX_BILLED = 2  # attempts per request that broke off after Claude had begun to answer
MAX_FAILED = 3  # attempts per request inside batches
MAX_IN_A_ROW = 5  # errors in a row, whatever the request
WAIT_SECONDS = 5.0  # after the first error, doubled after each further one
POLL_SECONDS = 30.0
Say = Callable[[str], None]
Sleep = Callable[[float], None]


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
            f" up to ${needed:.2f} (a reserve, not the expected bill), the limit is"
            f" ${limit:.2f}. Continue with `resume <folder> --confirm --limit-usd <more>`."
        )


class RunStopped(Exception):
    """Going on makes no sense or needs a decision."""


def real_client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    assert key is not None
    return anthropic.Anthropic(api_key=key.get_secret_value(), max_retries=0)


def _reason(exc: Exception) -> str:
    # Only class and status: an error text may repeat parts of the request
    return f"{type(exc).__name__} {getattr(exc, 'status_code', '')}".strip()


def _give_up(exc: anthropic.APIError) -> bool:
    if isinstance(exc, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
        return True
    return "credit balance" in str(exc).lower()


def _passing(exc: Exception) -> bool:
    """An error that may be gone in a moment: overload, rate limit, connection."""
    status = getattr(exc, "status_code", None)
    return status is None or status >= 500 or status in (408, 409, 429)


@dataclass
class _Errors:
    """Errors in a row, with a growing pause after each."""

    say: Say
    sleep: Sleep
    count: int = 0

    def add(self, what: str, wait: bool = True) -> None:
        self.count += 1
        if self.count >= MAX_IN_A_ROW:
            raise RunStopped(f"{self.count} errors in a row, the last one: {what}. Try later.")
        pause = WAIT_SECONDS * 2 ** (self.count - 1)
        self.say(f"{what}{f', next attempt in {pause:.0f} s' if wait else ''}")
        if wait:
            self.sleep(pause)


# --- One by one ----------------------------------------------------------------------


@dataclass
class _Sent:
    answer: Answer
    billed: float  # the answer's own cost, or the most it could be if it broke off
    again: bool = False  # worth another attempt


def _send(client: Any, item: Item) -> _Sent:
    began, started = time.monotonic(), False
    try:
        with client.beta.messages.stream(**item.params) as stream:
            started = True
            message = stream.get_final_message()
    except anthropic.APIError as exc:
        if _give_up(exc):
            raise RunStopped(f"The API refused the key or the account: {_reason(exc)}") from None
        # An answer that broke off was billed, but nobody says how much
        billed = item.at_most if started else 0.0
        return _Sent(Answer(ERROR, error=_reason(exc)), billed, started or _passing(exc))
    except Exception as exc:
        # A connection that breaks in the middle of a stream is not always an APIError
        if not started:
            raise
        return _Sent(Answer(ERROR, error=type(exc).__name__), item.at_most, True)
    answer = answer_of(message, time.monotonic() - began)
    answer.cost = prices.used(item.params["model"], answer.usage, batch=False)
    return _Sent(answer, answer.cost)


def _attempt(run: RunDir, item: Item, limit: float, client: Any) -> _Sent:
    if run.spent() + item.at_most > limit:
        raise LimitReached(run.spent(), item.at_most, limit)
    ref = f"{item.key}#{run.attempts(item.key) + 1}"
    run.note("start", ref=ref, keys=[item.key], at_most=item.at_most)
    try:
        sent = _send(client, item)
    except RunStopped:
        run.note("end", ref=ref, cost=0.0)
        raise
    run.save(item.key, sent.answer)
    run.note("end", ref=ref, cost=sent.billed)
    return sent


def run_direct(
    run: RunDir,
    items: list[Item],
    limit: float,
    client: Any,
    say: Say,
    sleep: Sleep = time.sleep,
) -> None:
    errors = _Errors(say, sleep)
    for number, item in enumerate(items, 1):
        billed = 0
        while run.missing([item.key]) and billed < MAX_BILLED:
            sent = _attempt(run, item, limit, client)
            answer = sent.answer
            if answer.status != ERROR:
                errors.count = 0
                say(f"{number}/{len(items)} {item.key}: {answer.status}, ${answer.cost:.4f}")
                break
            billed += sent.billed > 0
            again = sent.again and billed < MAX_BILLED
            errors.add(f"{number}/{len(items)} {item.key}: {answer.error}", wait=again)
            if not again:
                break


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


LOST = (
    "It is unknown whether the last batch was created ({reason}). Look at the batches in the"
    " Claude Console, then `resume <folder> --confirm --batch-id <id>`, or `--batch-id none`"
    " if there is no such batch."
)


def _submit(run: RunDir, part: list[Item], client: Any, say: Say) -> str | None:
    """Sends a batch. The reason, if the API turned it away for the moment."""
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
        batch = client.messages.batches.create(requests=requests)
    except anthropic.APIStatusError as exc:
        if exc.status_code >= 500:
            raise RunStopped(LOST.format(reason=_reason(exc))) from None
        run.note("end", ref=ref, cost=0.0)
        if not _passing(exc):
            raise RunStopped(f"The batch was not accepted: {_reason(exc)}") from None
        return _reason(exc)
    except anthropic.APIConnectionError as exc:
        raise RunStopped(LOST.format(reason=_reason(exc))) from None
    run.note("batch-id", ref=ref, id=batch.id)
    say(f"Sent batch {batch.id} with {len(part)} requests (reserve ${most:.2f}).")
    return None


def adopt(run: RunDir, batch_id: str, client: Any) -> None:
    """The owner's answer to LOST. An ID given this way can be corrected until the batch has
    been read; one the API returned cannot, or the run would pay twice."""
    lost = run.open_batch()
    if lost is None or (lost["id"] is not None and not lost["adopted"]):
        raise RunStopped("This run has no batch with an unknown ID.")
    if batch_id == "none":
        run.note("end", ref=lost["ref"], cost=0.0)
        return
    try:
        client.messages.batches.retrieve(batch_id)
    except anthropic.APIError as exc:
        raise RunStopped(f"No batch {batch_id!r} could be read: {_reason(exc)}.") from None
    run.note("batch-id", ref=lost["ref"], id=batch_id, adopted=True)


def _collect(run: RunDir, batch: dict[str, Any], models: dict[str, str], client: Any) -> int:
    """Stores the answers of an ended batch; how many of them can be used."""
    rows = list(client.messages.batches.results(batch["id"]))
    if any(row.custom_id not in batch["ids"] for row in rows):
        if batch["adopted"]:
            run.note("batch-id", ref=batch["ref"], id=None)
        raise RunStopped(
            f"Batch {batch['id']} does not belong to this run. {LOST.format(reason='wrong ID')}"
        )
    cost, usable = 0.0, 0
    for row in rows:
        key = batch["ids"][row.custom_id]
        if row.result.type == "succeeded":
            answer = answer_of(row.result.message)
            answer.cost = prices.used(models[key], answer.usage, batch=True)
            usable += 1
        else:
            answer = Answer(ERROR, error=f"batch {row.result.type}")
        cost += answer.cost
        run.save(key, answer)
    run.note("end", ref=batch["ref"], cost=cost, answers=usable)
    return usable


def _wait(batch_id: str, client: Any, say: Say, sleep: Sleep) -> None:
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


@dataclass
class _Batches:
    run: RunDir
    client: Any
    say: Say
    sleep: Sleep
    models: dict[str, str]
    failed: Counter[str] = field(default_factory=Counter)
    barren: int = 0  # batches in a row without one usable answer

    def read(self, batch: dict[str, Any]) -> None:
        """Reading costs nothing, so it is simply tried again."""
        errors = _Errors(self.say, self.sleep)
        while True:
            try:
                _wait(batch["id"], self.client, self.say, self.sleep)
                usable = _collect(self.run, batch, self.models, self.client)
                break
            except anthropic.APIError as exc:
                if not _passing(exc):
                    raise RunStopped(
                        f"Batch {batch['id']} could not be read: {_reason(exc)}."
                    ) from None
                errors.add(f"Batch {batch['id']}: {_reason(exc)}")
        self.failed.update(self.run.missing(batch["keys"]))
        self.barren = 0 if usable else self.barren + 1
        if self.barren >= MAX_FAILED:
            raise RunStopped(f"{self.barren} batches in a row without a usable answer.")
        self.say(f"Batch done, about ${self.run.spent():.2f} spent so far.")


def run_batches(
    run: RunDir,
    items: list[Item],
    limit: float,
    client: Any,
    say: Say,
    sleep: Sleep = time.sleep,
) -> None:
    work = _Batches(run, client, say, sleep, {i.key: i.params["model"] for i in items})
    errors = _Errors(say, sleep)
    while True:
        batch = run.open_batch()
        if batch is not None:
            if batch["id"] is None:
                raise RunStopped(LOST.format(reason="interrupted while sending"))
            work.read(batch)
            continue
        missing = set(run.missing([i.key for i in items]))
        todo = [i for i in items if i.key in missing and work.failed[i.key] < MAX_FAILED]
        if not todo:
            return
        part = next_part(todo, limit - run.spent())
        if not part:
            raise LimitReached(run.spent(), todo[0].at_most, limit)
        turned_away = _submit(run, part, client, say)
        if turned_away:
            errors.add(f"The batch was turned away: {turned_away}")
        else:
            errors.count = 0
