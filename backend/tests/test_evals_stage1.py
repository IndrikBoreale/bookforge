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
from evals.suites.cache import STEPS, CacheSuite, Layout, part_read
from evals.wire import Answer
from evals.workspace import open_workspace
from tests.helpers.evals import NO_JSON, FakeClient


@pytest.fixture(autouse=True)
def workspace():
    with open_workspace() as work:
        yield work


DRAFT = STEPS.index("draft")


def cache_run(tmp_path, suite: CacheSuite, share: float, after_draft: float = 1.0) -> list[str]:
    """`share`: how much of the book block every call after the first one reads, `after_draft`:
    how much of all the draft had in the cache the passage and its variant read."""
    cases = load("cache")
    with open_workspace():
        items = suite.items(cases, "x")
    run = RunDir.create(tmp_path, "cache", {})
    for item in items:
        step = STEPS.index(item.key.rsplit("/", 1)[1])
        usage = {"input": 10, "output": 1500, "cache_write_5m": 0, "cache_write_1h": 0}
        usage["cache_read"] = int(2000 * share)
        if step == 0:
            usage |= {"cache_write_1h": 2000, "cache_read": 0}
        elif step == DRAFT:
            usage["cache_write_5m"] = 3000
        elif step > DRAFT:
            usage["cache_read"] = int((2000 * share + 3000) * after_draft)
        run.save(item.key, Answer("truncated", usage=usage))
    return [c.state for c in suite.evaluate(run, cases).criteria]


def test_cache_compares_both_layouts(tmp_path):
    suite = CacheSuite()
    items = suite.items(load("cache"), "x")
    assert len(items) == 2 * 2 * len(STEPS)
    assert cache_run(tmp_path, suite, 1.0) == [PASS] * 4


def test_cache_each_round_starts_cold():
    items = CacheSuite().items(load("cache"), "x")
    rounds: dict[str, set[str]] = {}
    for item in items:
        layout, _case, number, _step = item.key.split("/")
        rounds.setdefault(f"{layout}/{number}", set()).add(item.params["system"][0]["text"])
    assert all(len(blocks) == 1 for blocks in rounds.values())  # one book block in all calls
    assert len(set.union(*rounds.values())) == len(rounds) == 4


def test_cache_layouts_differ_only_in_the_schema_calls():
    found: dict[str, dict[str, dict]] = {}
    for item in CacheSuite().items(load("cache"), "x"):
        layout, _case, number, step = item.key.split("/")
        if number == "1":
            found.setdefault(layout, {})[step] = item.params
    today, new = found["today-layout"], found["new-layout"]
    assert all("format" in today[s]["output_config"] for s in ("questions", "scenes"))
    assert not any("format" in params["output_config"] for params in new.values())
    # What the draft marks is what the passage and its second variant can read
    for steps in (today, new):
        cached = [(p["system"], p["messages"][0]["content"][:2]) for p in steps.values()]
        assert cached[DRAFT] == cached[DRAFT + 1] == cached[DRAFT + 2]
        assert steps["passage"]["messages"] != steps["variant"]["messages"]


@pytest.mark.parametrize(
    ("share", "after_draft", "states"),
    [
        (1.0, 1.0, [PASS, PASS]),
        (0.9, 0.9, [PASS, PASS]),
        (0.5, 1.0, [FAIL, PASS]),
        (1.0, 0.5, [PASS, FAIL]),
    ],
)
def test_cache_marks(tmp_path, share, after_draft, states):
    entered = []

    def switch_on():
        entered.append(1)
        return nullcontext()

    suite = CacheSuite([Layout(Arm(OPUS_55, "as shipped", 1500, "new-layout"), switch_on)])
    assert cache_run(tmp_path, suite, share, after_draft) == states
    assert entered


def test_cache_report_names_the_parts_that_were_read():
    """The Bible block is so small in the built-in case that the pass mark does not notice it."""
    for draft in (
        {"cache_read": 2000, "cache_write_1h": 0, "cache_write_5m": 600},  # new layout
        {"cache_read": 0, "cache_write_1h": 2000, "cache_write_5m": 600},  # today's
    ):
        found = [part_read({"cache_read": n}, draft) for n in (0, 2000, 2540, 2600)]
        assert found == [
            "nothing",
            "book block",
            "book block, context",
            "book block, context, Bible",
        ]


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


def test_json_sends_the_calls_as_the_app_does_with_the_switch_on_and_counts_valid_answers(tmp_path):
    bad = [False]

    def answer(params):
        assert "format" not in params["output_config"]
        task = params["messages"][-1]["content"]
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
        task = params["messages"][-1]["content"]
        key = "questions" if '"questions"' in task else "scenes"
        return json.dumps({key: GOOD[key]})

    assert json_run(tmp_path, answer) == state
