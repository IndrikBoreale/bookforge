"""Fakes for the quality comparison (backend/evals): the best possible answers, made from what a
case expects, and a stand-in for the SDK client that also has the Batch API."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx

from evals.cases import Case, Fact
from evals.graders import facts

NO_JSON = "Das kann ich leider nicht."
# The other parts of an approval answer, with something in them
PARTS = {
    "timeline": {"time_anchor": "Montag", "duration": "", "events": ["x"], "states": []},
    "tracking": {
        "thread_events": [],
        "new_threads": [{"title": "Wer war es?", "description": "x", "note": "x"}],
        "new_setups": [],
        "payoffs": [],
    },
}


def _in_wordings(fact: Fact) -> str:
    return " ".join(group[0].lstrip("~") for group in fact.wordings)


def _plain_fact(fact: Fact) -> bool:
    return facts.grade([fact], fact.fact).found == [fact.id]


def ideal(suite: str, case: Case) -> str:
    """The answer that has everything the case expects and nothing else."""
    book = case.book
    if suite == "entities":
        found = [
            {"type": e.type, "name": e.names[0], "aliases": [], "description": "x"}
            for e in book.entities.expected
        ]
        return json.dumps({"entities": found})
    if suite == "craft":
        findings = [
            {
                "category": w.categories[0],
                "severity": "medium",
                "quote": w.start,
                "comment": w.note,
                "suggestion": "x",
            }
            for w in book.craft
        ]
        return json.dumps({"summary": "x", "scenes": [], "findings": findings})
    if suite == "timeline":
        conflicts = [
            {
                "category": c.categories[0],
                "severity": "high",
                "entity": c.entity,
                "quote": c.start,
                "explanation": c.note,
                "suggestion": "x",
            }
            for c in book.timeline
        ]
        return json.dumps({"conflicts": conflicts})
    if suite == "approval":
        # The fact as it stands, or with words the grader surely takes for it
        said = [f.fact if _plain_fact(f) else _in_wordings(f) for f in book.approval]
        return json.dumps({"summary": "\n".join(f"- {s}" for s in said), **PARTS})
    raise ValueError(suite)


def nothing(suite: str) -> str:
    """An answer the app accepts that says nothing at all."""
    return {
        "entities": '{"entities": []}',
        "craft": '{"summary": "Gut.", "scenes": [], "findings": []}',
        "timeline": '{"conflicts": []}',
        "approval": '{"summary": "Es passiert einiges."}',
    }[suite]


def message(text: str, model: str, stop: str = "end_turn", **usage: int) -> SimpleNamespace:
    counts = {"input_tokens": 100, "output_tokens": 200, **usage}
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        stop_reason=stop,
        model=model,
        usage=SimpleNamespace(**counts),
    )


def api_error(kind: type, status: int, text: str = "x") -> Exception:
    request = httpx.Request("POST", "https://api.anthropic.com")
    return kind(text, response=httpx.Response(status, request=request), body=None)


class FakeClient:
    """`answer(params)` gives a text, a message (see `message`) or an exception to raise.
    Batches end on the second look; `sent` has every request that would have been paid."""

    def __init__(self, answer: Callable[[dict], Any]) -> None:
        self.answer = answer
        self.sent: list[dict[str, Any]] = []
        self.batches_sent: list[list[dict]] = []
        self.fail_create: Exception | None = None
        self.looks = 0
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))
        batches = SimpleNamespace(
            create=self._create, retrieve=self._retrieve, results=self._results
        )
        self.messages = SimpleNamespace(batches=batches)

    def _message(self, params: dict) -> SimpleNamespace:
        found = self.answer(params)
        if isinstance(found, Exception):
            raise found
        return message(found, params["model"]) if isinstance(found, str) else found

    @contextmanager
    def _stream(self, **params: Any) -> Iterator[Any]:
        self.sent.append(params)
        reply = self._message(params)
        yield SimpleNamespace(get_final_message=lambda: reply)

    def _create(self, requests: list[dict]) -> SimpleNamespace:
        if self.fail_create is not None:
            raise self.fail_create
        self.sent += [r["params"] for r in requests]
        self.batches_sent.append(requests)
        return SimpleNamespace(id=f"msgbatch_{len(self.batches_sent)}")

    def _retrieve(self, batch_id: str) -> SimpleNamespace:
        if batch_id not in [f"msgbatch_{n + 1}" for n in range(len(self.batches_sent))]:
            raise api_error(anthropic.NotFoundError, 404)
        self.looks += 1
        return SimpleNamespace(
            processing_status="ended" if self.looks % 2 == 0 else "in_progress",
            request_counts=SimpleNamespace(processing=1),
        )

    def _results(self, batch_id: str) -> Iterator[Any]:
        for request in reversed(self.batches_sent[int(batch_id.rsplit("_", 1)[1]) - 1]):
            try:
                reply = self._message(request["params"])
                result = SimpleNamespace(type="succeeded", message=reply)
            except Exception:
                result = SimpleNamespace(type="errored")
            yield SimpleNamespace(custom_id=request["custom_id"], result=result)
