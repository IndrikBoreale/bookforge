"""The suites from the request the app builds to the verdict, with fakes instead of Claude."""

import json
from contextlib import nullcontext

import pytest

from app.config import get_settings
from app.llm import profiles
from evals import runner
from evals.arms import OPUS_55, Arm, check, use
from evals.cases import load, pick
from evals.graders.matching import Grade
from evals.report import markdown, other_models
from evals.rundir import RunDir, fingerprint
from evals.scoring import (
    FAIL,
    INCOMPLETE,
    LOOK,
    PASS,
    ArmStats,
    Graded,
    Mark,
    interval,
    judge,
    number,
    percent,
    unseen,
)
from evals.suites import SUITES
from evals.suites.cache import NOT_AVAILABLE, STEPS, CacheSuite, Layout
from evals.wire import OK, Answer, capture, replay
from evals.workspace import open_workspace
from tests.helpers.evals import NO_JSON, FakeClient, ideal, message, nothing

STAGE_2 = ["entities", "craft", "timeline", "approval"]
FEW = {
    "entities": ["c01", "e04"],
    "craft": ["c01", "c02"],
    "timeline": ["k01", "t01", "t02"],
    "approval": ["k01", "k02"],
}


@pytest.fixture(autouse=True)
def workspace():
    with open_workspace() as work:
        yield work


def few(name: str):
    return pick(load(SUITES[name].section), FEW[name])


def states(name: str, tmp_path, answer) -> list[str]:
    """Runs a stage 2 suite on a few cases; `answer(arm, case, run)` is what Claude says."""
    suite, cases = SUITES[name], few(name)
    by_id = {c.id: c for c in cases}
    items = suite.items(cases, "x")
    texts = {}
    for item in items:
        arm, case, run = item.key.split("/")
        texts.setdefault(fingerprint(item.params), []).append(answer(arm, by_id[case], int(run)))
    # The fake batch hands its results back in reverse order
    client = FakeClient(lambda p: texts[fingerprint({**p, "betas": betas})].pop())
    betas = items[0].params["betas"]
    run = RunDir.create(tmp_path, name, {})
    runner.run_batches(run, items, 50, client, lambda _t: None, sleep=lambda _s: None)
    with open_workspace():
        result = suite.evaluate(run, cases)
    text = markdown(run, suite, result.criteria, result.details, items, cases)
    assert "| Arm |" in text
    return [c.state for c in result.criteria]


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
    assert set(found) == {PASS}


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


def test_one_bad_run_is_enough_to_lose_a_critical_fact(tmp_path):
    def answer(arm, case, run):
        good = arm != "opus-5.5-low" or run != 2
        return ideal("approval", case) if good else nothing("approval")

    found = states("approval", tmp_path, answer)
    # First candidate: both marks and the other parts, second one: the critical facts fail
    assert found[:3] == [PASS, PASS, PASS]
    assert found[3] == FAIL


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
    assert {c.state for c in result.criteria} == {INCOMPLETE}


def test_more_false_alarms_on_planted_chapters_call_for_a_look(tmp_path):
    def answer(arm, case, run):
        found = json.loads(ideal("timeline", case))
        if arm == "sonnet-5.6-medium" and case.id == "t02-almhof":
            extra = {"category": "time", "severity": "low", "entity": "Bussard", "quote": "Bussard"}
            found["conflicts"].append(extra | {"explanation": "x", "suggestion": "x"})
        return json.dumps(found)

    assert states("timeline", tmp_path, answer) == [PASS, PASS, LOOK]


@pytest.mark.parametrize("part", ["timeline", "tracking"])
@pytest.mark.parametrize("loss", ["missing", "empty"])
def test_an_approval_part_that_is_gone_fails_the_arm(part, loss, tmp_path):
    def answer(arm, case, run):
        found = json.loads(ideal("approval", case))
        if arm == "opus-5.5-low" and run == 1 and case.id.startswith("k01"):
            if loss == "missing":
                del found[part]
            else:
                found[part] = {k: type(v)() for k, v in found[part].items()}
        return json.dumps(found)

    found = states("approval", tmp_path, answer)
    assert found == [PASS, PASS, PASS, PASS, PASS, FAIL]
    (folder,) = tmp_path.iterdir()
    parts = (folder / "parts.md").read_text("utf-8")
    assert "Wer war es?" in parts
    assert ("k01-leuchtfeuer, opus-5.5-low, run 1: " + part) not in parts


def test_an_approval_part_the_app_cannot_read_costs_the_whole_answer(tmp_path):
    def answer(arm, case, run):
        found = json.loads(ideal("approval", case))
        if arm == "opus-5.5-low" and run == 1:
            found["timeline"] = "?"
        return json.dumps(found)

    critical, _share, parts = states("approval", tmp_path, answer)[3:]
    assert (critical, parts) == (FAIL, FAIL)


def test_a_part_todays_arm_does_not_deliver_either_is_no_loss(tmp_path):
    def answer(arm, case, run):
        return json.dumps({"summary": json.loads(ideal("approval", case))["summary"]})

    assert set(states("approval", tmp_path, answer)) == {PASS}


@pytest.mark.parametrize("stop", ["max_tokens", "refusal", "schema_enforcement_failed"])
def test_an_unusable_answer_of_todays_arm_does_not_lower_the_bar(stop, tmp_path):
    today = SUITES["craft"].arms[0].name

    def answer(arm, case, run):
        if arm == today and run == 1:
            return message("", "claude", stop=stop)
        return ideal("craft", case) if arm == today else nothing("craft")

    assert set(states("craft", tmp_path, answer)) == {INCOMPLETE}


def arm(*grades: Grade) -> ArmStats:
    return ArmStats("x", [Graded(f"c{n}", 1, g) for n, g in enumerate(grades)])


def recall(stats: ArmStats, least: float) -> Mark:
    return Mark("recall", "", lambda k, c: stats.recall(k, None, c), least, True, percent)


def verdict(stats: ArmStats, least: float = 0.95) -> str:
    return judge(recall(stats, least), stats, stats, stats.cases()).state


def test_a_verdict_that_hangs_on_a_doubtful_match_is_left_to_the_owner():
    sure = Grade(found=["a", "b"])
    doubtful = Grade(found=["a"], missed=["b"], doubtful=[("b", "?")])
    assert verdict(arm(sure, sure)) == PASS
    assert verdict(arm(doubtful, doubtful)) == LOOK
    assert verdict(arm(Grade(missed=["a"]), Grade(missed=["a"]))) == FAIL


def test_a_mark_inside_the_interval_is_left_to_the_owner():
    """Eleven perfect chapters and one with nothing: 91.7 % on average, but it depends on which
    chapters one happens to have."""
    good, bad = Grade(found=["a"]), Grade(missed=["a"])
    stats = arm(*[good] * 11, bad)
    assert verdict(stats, 0.90) == LOOK
    assert verdict(stats, 0.60) == PASS
    low, high = interval(recall(stats, 0).measure, stats.cases())
    assert low < 11 / 12 < high <= 1


def test_three_runs_of_a_chapter_do_not_count_as_three_chapters():
    good, bad = Grade(found=["a"]), Grade(missed=["a"])
    once = arm(*[good] * 5, bad)
    thrice = ArmStats("x", [Graded(r.case, n, r.grade) for r in once.rows for n in (1, 2, 3)])
    measured = [interval(recall(s, 0).measure, once.cases()) for s in (once, thrice)]
    assert measured[0] == measured[1]


def test_what_a_set_without_a_difference_can_still_hide():
    assert unseen(12) == pytest.approx(0.221, abs=0.001)
    assert unseen(6) > unseen(12) > unseen(1000)


def test_a_strict_mark_fails_whatever_the_sample_says():
    stats = arm(*[Grade(found=["a"])] * 11, Grade(missed=["a"], critical_missed=["a"]))
    lost = [case for case, _text in stats.critical_missed(True)]
    for strict, state in ((True, FAIL), (False, LOOK)):
        mark = Mark(
            "x", "", lambda _k, c: sum(lost.count(x) for x in c), 0, False, number, strict=strict
        )
        assert judge(mark, stats, stats, stats.cases()).state == state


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


# --- Stage 1 -------------------------------------------------------------------------


def test_the_app_decides_how_long_an_answer_may_be():
    """Only the cache suite cuts its answers, which nobody reads."""
    found = {}
    for name in STAGE_2:
        with open_workspace():
            items = SUITES[name].items(few(name), "x")
        found[name] = {i.params["max_tokens"] for i in items}
    assert found == {
        "entities": {8000},
        "craft": {16000},
        "timeline": {16000},
        "approval": {12000},
    }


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


def test_the_workspace_uses_the_shipped_models(monkeypatch):
    monkeypatch.setenv("BOOKFORGE_MODEL_REVIEW", "claude-haiku-5-5")
    with open_workspace():
        assert get_settings().bookforge_model_review == "claude-sonnet-5-5"
