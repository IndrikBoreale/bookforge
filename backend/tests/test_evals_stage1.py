"""The two suites of stage 1: cache reads, and JSON without an API schema."""

import json
from contextlib import nullcontext

import pytest

from evals import runner
from evals.arms import OPUS_55, Arm
from evals.cases import load
from evals.rundir import RunDir
from evals.scoring import (
    FAIL,
    PASS,
)
from evals.suites import SUITES
from evals.suites.cache import NOT_AVAILABLE, STEPS, CacheSuite, Layout
from evals.wire import Answer
from evals.workspace import open_workspace
from tests.helpers.evals import NO_JSON, FakeClient


@pytest.fixture(autouse=True)
def workspace():
    with open_workspace() as work:
        yield work


def cache_run(tmp_path, suite: CacheSuite, share: float) -> list[str]:
    cases = load("cache")
    with open_workspace():
        items = suite.items(cases, "x")
    run = RunDir.create(tmp_path, "cache", {})
    for item in items:
        first = item.key.endswith(STEPS[0])
        usage = {"input": 10, "output": 1500, "cache_write_5m": 0}
        usage |= {"cache_write_1h": 2000 if first else 0}
        usage |= {"cache_read": 0 if first else int(2000 * share)}
        run.save(item.key, Answer("truncated", usage=usage))
    return [c.state for c in suite.evaluate(run, cases).criteria]


def test_cache_todays_layout_runs_and_the_new_one_is_not_available_yet(tmp_path):
    suite = CacheSuite()
    items = suite.items(load("cache"), "x")
    assert len(items) == 2 * len(STEPS)
    assert cache_run(tmp_path, suite, 1.0) == [PASS, NOT_AVAILABLE]


def test_cache_each_round_starts_cold():
    items = CacheSuite().items(load("cache"), "x")
    first = {i.key.split("/")[2]: i.params["system"][0]["text"] for i in items}
    assert first["1"] != first["2"]
    round_one = {i.params["system"][0]["text"] for i in items if i.key.split("/")[2] == "1"}
    assert len(round_one) == 1  # the same book block in all four calls


@pytest.mark.parametrize(("share", "state"), [(0.95, PASS), (0.5, FAIL), (0.0, FAIL)])
def test_cache_a_new_layout_plugs_in(tmp_path, share, state):
    entered = []

    def switch_on():
        entered.append(1)
        return nullcontext()

    suite = CacheSuite([Layout(Arm(OPUS_55, "as shipped", 1500, "new-layout"), switch_on)])
    assert cache_run(tmp_path, suite, share) == [state]
    assert entered


def json_run(tmp_path, answer) -> str:
    suite, cases = SUITES["json"], load("plan")
    with open_workspace():
        items = suite.items(cases, "x")
    run = RunDir.create(tmp_path, "json", {})
    runner.run_direct(run, items, 50, FakeClient(answer), lambda _t: None)
    (criterion,) = suite.evaluate(run, cases).criteria
    return criterion.state


GOOD = {
    "questions": [
        {
            "question": "Wer weiß es?",
            "options": ["A", "B"],
            "entity_name": None,
            "entity_type": None,
        }
    ],
    "scenes": [
        {"title": "A", "pov": "", "place": "", "time": "", "characters": [], "summary": "B"}
    ],
}


def test_json_moves_the_schema_into_the_prompt_and_counts_valid_answers(tmp_path):
    bad = [False]

    def answer(params):
        assert "format" not in params["output_config"]
        task = params["messages"][-1]["content"][-1]["text"]
        assert "JSON" in task and "additionalProperties" in task
        key = "questions" if '"questions"' in task else "scenes"
        broken = bad[0] and key == "scenes"
        return NO_JSON if broken else json.dumps({key: GOOD[key]})

    assert json_run(tmp_path / "good", answer) == PASS
    bad[0] = True
    assert json_run(tmp_path / "bad", answer) == FAIL


@pytest.mark.parametrize(("broken", "state"), [(1, PASS), (2, FAIL)])
def test_json_is_decided_by_the_plain_count(tmp_path, broken, state):
    left = [broken]

    def answer(params):
        if left[0]:
            left[0] -= 1
            return NO_JSON
        task = params["messages"][-1]["content"][-1]["text"]
        key = "questions" if '"questions"' in task else "scenes"
        return json.dumps({key: GOOD[key]})

    assert json_run(tmp_path, answer) == state
