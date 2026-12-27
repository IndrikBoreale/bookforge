"""Shared fake Claudes for tests: `FakeLLM` for direct calls, `FakeBatch` for the Batch API.

    fake = FakeLLM({"questions": {"questions": [...]}}).install()
    fake = FakeLLM({Answer: lambda call: {...}}, fallback=FakeClaude()).install()
    batch = FakeBatch(lambda custom_id, params: "...").install()

Unscripted calls get the offline fake's answer (`app/llm/fake.py`): valid JSON for any
schema, placeholder prose otherwise.
"""

import json
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from app.llm import client as llm
from app.llm import fake as offline
from app.llm.blocks import system_text
from app.llm.schema import strict_schema


def flat(kwargs: dict) -> dict:
    """A recorded call with the system blocks as one text and a cached prefix put in front
    of the prompt, as Claude reads them. The prefix stays available under `prefix`."""
    out = {**kwargs, "system": system_text(kwargs["system"])}
    if kwargs.get("prefix"):
        out["prompt"] = f"{kwargs['prefix']}\n\n{kwargs['prompt']}"
    return out


def _text(answer: Any) -> str:
    return answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)


class FakeLLM:
    """Answers each call from `answers`, keyed by

    - an answer model: the call's schema is `strict_schema(model)`,
    - a property name of the call's schema (e.g. "questions"),
    - any other text: the prompt or system prompt contains it (calls without a schema).

    An answer is a str (returned as is), JSON data (dumped) or `fn(call) -> either`. A call
    nothing matches goes to `fallback(**kwargs)` if given, fails with "unexpected call" if
    `strict`, else gets the offline fake's answer.
    Every call is recorded in `calls` with its raw keyword arguments."""

    def __init__(
        self, answers: dict | None = None, fallback: Callable | None = None, strict: bool = False
    ):
        self.answers = dict(answers or {})
        self.fallback, self.strict = fallback, strict
        self.calls: list[dict] = []

    def _matches(self, key: Any, call: dict) -> bool:
        schema = call.get("schema")
        if isinstance(key, type) and issubclass(key, BaseModel):
            return schema == strict_schema(key)
        if schema:
            return key in schema.get("properties", {})
        return key in call["prompt"] or key in system_text(call["system"])

    def __call__(self, **kwargs: Any) -> str:
        self.calls.append(kwargs)
        for key, answer in self.answers.items():
            if self._matches(key, kwargs):
                return _text(answer(kwargs) if callable(answer) else answer)
        if self.fallback is not None:
            return self.fallback(**kwargs)
        if self.strict:
            raise AssertionError(f"unexpected call: {kwargs['prompt'][-200:]}")
        return offline._answer(kwargs.get("schema"), kwargs.get("prefix"), kwargs["prompt"])

    def calls_for(self, key: Any) -> list[dict]:
        """The recorded calls `key` matches (see the class docstring)."""
        return [c for c in self.calls if self._matches(key, c)]

    def install(self) -> "FakeLLM":
        llm.set_llm(self)
        stream = getattr(self.fallback, "stream", None)
        if stream is not None:
            llm.set_stream_llm(stream)
        return self


def _prompt(params: dict) -> str:
    content = params["messages"][0]["content"]
    return content if isinstance(content, str) else " ".join(c["text"] for c in content)


class FakeBatch:
    """Batch API stand-in. Each submitted batch gets the ID `batch-<n>`.

    A poll reports `in_progress` while `status` is not "ended" and for the next `pending`
    polls (a counter that each such poll lowers); then every request is answered by
    `answer(custom_id, params)` (default: the offline fake, JSON for a schema request).
    IDs in `fail` fail with `llm.refused`; `results`, when set, replaces the computed
    results. `usage` travels along per result, also of a refused one: it is billed."""

    def __init__(
        self,
        answer: Callable[[str, dict], Any] | None = None,
        *,
        status: str = "ended",
        pending: int = 0,
        usage: dict | None = None,
    ):
        self.answer = answer
        self.status, self.pending, self.usage = status, pending, usage
        self.batches: list[list[dict]] = []
        self.fail: set[str] = set()
        self.results: dict | None = None
        self.polls = 0

    @property
    def requests(self) -> list[dict]:
        """The requests of the last batch."""
        return self.batches[-1] if self.batches else []

    def submit(self, requests: list[dict]) -> str:
        self.batches.append(requests)
        return f"batch-{len(self.batches)}"

    def _result(self, custom_id: str, params: dict) -> dict:
        if custom_id in self.fail:
            result = {"ok": False, "error": "llm.refused"}
        elif self.answer is not None:
            result = {"ok": True, "text": _text(self.answer(custom_id, params))}
        else:
            schema = params.get("output_config", {}).get("format", {}).get("schema")
            result = {"ok": True, "text": offline._answer(schema, _prompt(params))}
        if self.usage is not None:
            result |= {"model": params.get("model", "m"), "usage": self.usage}
        return result

    def poll(self, batch_id: str) -> dict:
        self.polls += 1
        requests = self.batches[int(batch_id.removeprefix("batch-")) - 1]
        if self.status != "ended" or self.pending:
            self.pending = max(0, self.pending - 1)
            return {"status": "in_progress", "counts": {"processing": len(requests)}}
        results = self.results
        if results is None:
            results = {r["custom_id"]: self._result(r["custom_id"], r["params"]) for r in requests}
        return {"status": "ended", "counts": {"succeeded": len(results)}, "results": results}

    def install(self) -> "FakeBatch":
        llm.set_batch(self.submit, self.poll)
        return self


def split_approval(kwargs: dict, ask: Callable[..., str]) -> str | None:
    """The answer to the approval's shared call (generation/approval.py), put together from
    `ask` answering each part the way the separate calls did: the summary as text without a
    schema, every other part with its own answer schema. None for any other call, so a fake
    can start with `if (answer := split_approval(kwargs, self)) is not None: return answer`."""
    from app.generation import approval

    properties = (kwargs.get("schema") or {}).get("properties", {})
    if "summary" not in properties or not set(properties) - {"summary"} <= set(approval._parts):
        return None
    answer = {"summary": ask(**{**kwargs, "schema": None})}
    for key in properties:
        if key != "summary":
            schema = strict_schema(approval._parts[key].answer)
            try:  # A part the fake cannot answer is left out, as a failed call was
                answer[key] = json.loads(ask(**{**kwargs, "schema": schema}))
            except Exception:
                continue
    return json.dumps(answer, ensure_ascii=False)


def legacy_approval(fn: Callable[..., str]) -> Callable[..., str]:
    """`fn` with the approval's shared call split as in `split_approval`, so fakes written
    for the separate summary, timeline and tracking calls keep working (conftest wraps
    every fake that `llm.set_llm` installs). The real API is never wrapped."""
    if fn is llm.anthropic_llm or getattr(fn, "splits_approval", False):
        return fn

    def wrapped(**kwargs: Any) -> str:
        answer = split_approval(kwargs, fn)
        return fn(**kwargs) if answer is None else answer

    wrapped.splits_approval = True  # type: ignore[attr-defined]
    return wrapped
