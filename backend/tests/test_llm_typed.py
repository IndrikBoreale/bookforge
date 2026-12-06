"""app/llm/typed.py: typed Claude calls and Batch API results, and the shared test fakes."""

import json
from typing import Literal

import pytest
from pydantic import BaseModel

from app.costs import tracker
from app.errors import AppError
from app.llm import client as llm
from app.llm import typed
from app.llm.schema import strict_schema
from tests.helpers.llm import FakeBatch, FakeLLM


class Finding(BaseModel):
    quote: str
    severity: Literal["low", "high"]
    tags: list[str] = []


class Answer(BaseModel):
    summary: str
    findings: list[Finding]
    count: int


def test_lenient_drops_invalid_items_and_fills_gaps():
    raw = {
        "count": 2,
        "findings": [
            {"quote": "a", "severity": "low", "tags": ["x", 3]},
            {"quote": "b", "severity": "huge"},
            {"severity": "high"},
            "junk",
        ],
    }
    answer = typed.lenient(raw, Answer)
    assert answer.summary == ""
    assert answer.findings == [
        Finding(quote="a", severity="low", tags=["x"]),
        Finding(quote="", severity="high"),
    ]
    assert typed.lenient({"summary": "s", "findings": "no list", "count": 1}, Answer).findings == []
    with pytest.raises(AppError) as exc:
        typed.parse({"summary": "s", "findings": []}, Answer)  # count missing
    assert exc.value.detail["code"] == "llm.invalid_json"
    with pytest.raises(AppError):
        typed.parse([], Answer)


def test_complete_model_uses_profile_schema_and_action(monkeypatch):
    answer = {"summary": "s", "findings": [{"quote": "q", "severity": "high"}], "count": 1}
    fake = FakeLLM({Answer: answer}).install()
    booked = []
    real = tracker.usage_context

    def spy(*args, **kwargs):
        booked.append(kwargs.get("action"))
        return real(*args, **kwargs)

    monkeypatch.setattr(tracker, "usage_context", spy)
    result = typed.complete_model(Answer, profile="craft", system="sys", prompt="p")
    with real(action="review"):
        typed.complete_model(Answer, profile="craft", system="sys", prompt="p")
    typed.complete_model(Answer, profile="craft", action="x", system="sys", prompt="p")
    assert result.findings[0].quote == "q"
    assert booked == ["craft", "review", "x"]
    call = fake.calls[0]
    assert call["schema"] == strict_schema(Answer) and call["effort"] == "medium"


def test_fake_llm_falls_back_to_the_offline_fake():
    FakeLLM().install()
    result = typed.complete_model(Answer, profile="craft", system="s", prompt="p")
    assert result.count >= 1 and result.findings


def test_batch_result():
    assert typed.batch_result({"ok": True, "text": " Recap "}) == "Recap"
    ok = {"ok": True, "text": json.dumps({"summary": "s", "findings": [], "count": 3})}
    assert typed.batch_result(ok, Answer).count == 3
    assert typed.batch_result(ok, dict)["count"] == 3
    cases = [
        (None, None, "batch.missing"),
        ({"ok": False, "error": "llm.refused"}, None, "llm.refused"),
        ({"ok": True, "text": " "}, None, "llm.empty"),
        ({"ok": True, "text": "not json"}, Answer, "llm.invalid_json"),
        ({"ok": True, "text": "[]"}, dict, "llm.invalid_json"),
    ]
    for outcome, model, code in cases:
        with pytest.raises(AppError) as exc:
            typed.batch_result(outcome, model)
        assert exc.value.detail["code"] == code


def test_fake_batch_answers_with_the_offline_fake():
    FakeBatch(pending=1).install()
    request = llm.batch_request("ch-1", system="s", prompt="p", schema=strict_schema(Answer))
    batch_id = llm.batch_submit([request])
    assert llm.batch_poll(batch_id)["status"] == "in_progress"
    result = llm.batch_poll(batch_id)["results"]["ch-1"]
    assert typed.batch_result(result, Answer).findings
