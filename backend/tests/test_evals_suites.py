"""The suites from the request the app builds to the verdict, with fakes instead of Claude."""

import json

import pytest

from app.config import get_settings
from app.llm import profiles
from evals.arms import OPUS_55, Arm, check, use
from evals.cases import load
from evals.report import other_models
from evals.rundir import RunDir, fingerprint
from evals.scoring import (
    FAIL,
    INCOMPLETE,
    INFO,
    LOOK,
    PASS,
)
from evals.suites import SUITES
from evals.wire import OK, Answer, capture, replay
from evals.workspace import open_workspace
from tests.helpers.evals import NO_JSON, ideal, message, nothing
from tests.helpers.evals_runs import STAGE_2, few, states


@pytest.fixture(autouse=True)
def workspace():
    with open_workspace() as work:
        yield work


@pytest.mark.parametrize("name", STAGE_2)
def test_every_request_carries_its_arm(name):
    suite = SUITES[name]
    items = suite.items(few(name), "x")
    assert len(items) == len(few(name)) * len(suite.arms) * suite.runs
    by_name = {a.name: a for a in suite.arms}
    for item in items:
        check(item.params, by_name[item.key.split("/")[0]])
        assert "fallbacks" not in item.params


@pytest.mark.parametrize("name", STAGE_2)
def test_requests_are_the_same_in_every_process(name):
    """A run is resumed only if its prompts did not change."""
    with open_workspace():
        first = [fingerprint(i.params) for i in SUITES[name].items(few(name), "x")]
    with open_workspace():
        assert first == [fingerprint(i.params) for i in SUITES[name].items(few(name), "x")]


@pytest.mark.parametrize("name", STAGE_2)
def test_perfect_answers_pass(name, tmp_path):
    found = states(name, tmp_path, lambda arm, case, run: ideal(name, case))
    # The false alarms of the craft suite are only shown
    assert found == [PASS, INFO] if name == "craft" else set(found) == {PASS}


@pytest.mark.parametrize("name", STAGE_2)
@pytest.mark.parametrize("bad", ["nothing", "no_json", "refused"])
def test_a_candidate_that_says_nothing_fails(name, bad, tmp_path):
    today = SUITES[name].arms[0].name

    def answer(arm, case, run):
        if arm == today:
            return ideal(name, case)
        if bad == "refused":
            return message("", "claude", stop="refusal")
        return nothing(name) if bad == "nothing" else NO_JSON

    assert FAIL in states(name, tmp_path, answer)


def test_conflicts_on_clean_chapters_fail(tmp_path):
    def answer(arm, case, run):
        if arm == "sonnet-5.6-medium" and case.id.startswith("k"):
            conflict = {"category": "time", "severity": "low", "entity": "Isla"}
            conflict |= {"quote": "Es ist noch dran.", "explanation": "x", "suggestion": "x"}
            return json.dumps({"conflicts": [conflict]})
        return ideal("timeline", case)

    assert states("timeline", tmp_path, answer) == [PASS, FAIL, PASS]


def test_missing_answers_give_no_verdict(tmp_path):
    suite, cases = SUITES["craft"], few("craft")
    result = suite.evaluate(RunDir.create(tmp_path, "craft", {}), cases)
    assert [c.state for c in result.criteria] == [INCOMPLETE, INFO]


def test_more_false_alarms_on_planted_chapters_call_for_a_look(tmp_path):
    def answer(arm, case, run):
        found = json.loads(ideal("timeline", case))
        if arm == "sonnet-5.6-medium" and case.id == "t02-almhof":
            extra = {"category": "time", "severity": "low", "entity": "Bussard", "quote": "Bussard"}
            found["conflicts"].append(extra | {"explanation": "x", "suggestion": "x"})
        return json.dumps(found)

    assert states("timeline", tmp_path, answer) == [PASS, PASS, LOOK]


def test_one_false_alarm_on_the_clean_chapters_is_allowed(tmp_path):
    def answer(limit):
        def said(arm, case, run):
            if arm == "sonnet-5.6-medium" and case.id.startswith("k") and run <= limit:
                conflict = {"category": "time", "severity": "low", "entity": "Isla"}
                conflict |= {"quote": "Es ist noch dran.", "explanation": "x", "suggestion": "x"}
                return json.dumps({"conflicts": [conflict]})
            return ideal("timeline", case)

        return said

    for limit, state in ((1, PASS), (2, FAIL)):
        assert states("timeline", tmp_path / str(limit), answer(limit))[1] == state


def test_an_arm_changes_only_this_process_and_only_inside_the_block():
    before = profiles.kwargs("craft")
    with use("craft", Arm("claude-sonnet-5-6", "low", 1)):
        found = profiles.kwargs("craft")
        assert (found["model"], found["effort"]) == ("claude-sonnet-5-6", "low")
    assert profiles.kwargs("craft") == before


def test_a_request_for_another_model_is_noticed():
    with pytest.raises(RuntimeError, match="not for arm"):
        check({"model": OPUS_55, "output_config": {"effort": "low"}}, Arm(OPUS_55, "high", 1))
    item = SUITES["craft"].items(few("craft"), "x")[0]
    answers = {item.key: Answer(OK, model="claude-haiku-5-5")}
    assert len(other_models(answers, [item])) == 1


def test_capture_and_replay_never_reach_the_sdk():
    suite, case = SUITES["entities"], few("entities")[0]
    slug = suite.create(case)
    params = capture(lambda: suite.call(slug, case))
    assert case.text[:80] in json.dumps(params, ensure_ascii=False).replace("\\n", "\n")
    with replay(ideal("entities", case)) as stub:
        assert len(suite.call(slug, case)) == len(case.book.entities.expected)
    assert len(stub.requests) == 1
    with pytest.raises(RuntimeError, match="did not call"):
        capture(lambda: None)


def test_only_unusable_answers_of_todays_arm_are_asked_again_and_only_once(tmp_path):
    suite, cases = SUITES["craft"], few("craft")
    run = RunDir.create(tmp_path, "craft", {})
    for item in suite.items(cases, "x"):
        run.save(item.key, Answer(OK, ideal("craft", cases[0])))
    today, candidate = (a.name for a in suite.arms)
    cut, unread = f"{today}/c01-werft/1", f"{today}/c02-salz/3"
    run.save(cut, Answer("truncated", "{"))
    run.save(unread, Answer(OK, NO_JSON))
    run.save(f"{candidate}/c01-werft/1", Answer("refused"))
    assert suite.worth_asking_again(run, cases) == [cut, unread]
    run.ask_again([cut, unread])
    assert run.missing([cut, unread]) == [cut, unread]
    again = RunDir(run.path)
    assert suite.worth_asking_again(again, cases) == []
    # No new answer came: the old one stands
    assert again.answers[cut].status == "truncated"
    again.save(cut, Answer("error"))
    assert RunDir(run.path).answers[cut].status == "truncated"


@pytest.mark.parametrize("name", [*STAGE_2, "passages", "drafts"])
def test_a_good_answer_is_never_asked_again(name, tmp_path):
    """`resume` looks at the answers after it has built all requests in the same workspace."""
    suite = SUITES[name]
    cases = load(suite.section)[:2]
    run = RunDir.create(tmp_path, name, {})
    by_id = {c.id: c for c in cases}
    for item in suite.items(cases, "x"):
        case = by_id[item.key.split("/")[1]]
        run.save(item.key, Answer(OK, ideal(name, case) if name in STAGE_2 else "Ein Text."))
    assert suite.worth_asking_again(run, cases) == []


def test_the_app_decides_how_long_an_answer_may_be():
    """Only the cache suite cuts its answers, which nobody reads."""
    found = {}
    for name in STAGE_2:
        with open_workspace():
            items = SUITES[name].items(few(name), "x")
        found[name] = {i.params["max_tokens"] for i in items}
    assert found == {
        "entities": {16_000},
        "craft": {16000},
        "timeline": {16000},
        "approval": {12000},
    }


def test_the_workspace_uses_the_shipped_models(monkeypatch):
    monkeypatch.setenv("BOOKFORGE_MODEL_REVIEW", "claude-haiku-5-5")
    with open_workspace():
        assert get_settings().bookforge_model_review == "claude-sonnet-5-5"
