"""From graded answers to a verdict: small samples, doubts, and chapters that are left out."""

import pytest

from evals.graders.matching import Grade
from evals.scoring import (
    FAIL,
    INCOMPLETE,
    INFO,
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
from evals.suites.base import gaps
from evals.suites.craft import recall_mark
from evals.workspace import open_workspace
from tests.helpers.evals import ideal
from tests.helpers.evals_runs import arm, few, states


@pytest.fixture(autouse=True)
def workspace():
    with open_workspace() as work:
        yield work


def with_gaps(count: int) -> tuple[ArmStats, ArmStats]:
    """Today's arm finds everything but has no usable answer for the first `count` of twelve
    chapters; the candidate finds nothing."""
    good, bad = Grade(found=["a"]), Grade(missed=["a"])
    today = arm(*[good] * 12)
    today.rows[:count] = [Graded(f"c{n}", 1, bad, "refused") for n in range(count)]
    return arm(*[bad] * 12), today


def compare(candidate: ArmStats, today: ArmStats):
    return judge(recall_mark("recall", 0.05, candidate, today), candidate, today, today.cases())


def test_a_chapter_without_an_answer_of_todays_arm_is_left_out_for_both():
    candidate, today = with_gaps(1)
    found = compare(candidate, today)
    assert found.state == FAIL
    assert "0.0 %, today 100.0 %" in found.value  # not lowered by the empty answer
    assert "without c0" in found.value
    assert "c0" in gaps(RunDirStub(), today, today.cases())[0]


def test_from_three_such_chapters_on_nothing_is_compared():
    assert compare(*with_gaps(2)).state == FAIL
    assert compare(*with_gaps(3)).state == INCOMPLETE
    # A mark that does not need today's arm is judged all the same
    candidate, today = with_gaps(3)
    least = recall(candidate, 0.95)
    assert judge(least, candidate, today, today.cases()).state == FAIL


class RunDirStub:
    @staticmethod
    def asked_again() -> set[str]:
        return set()


def recall(stats: ArmStats, least: float) -> Mark:
    return Mark(
        "recall", lambda _c: "", lambda k, c: stats.recall(k, None, c), least, True, percent
    )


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


def test_a_plain_mark_is_decided_by_its_count_and_only_shows_the_interval():
    stats = arm(*[Grade(found=["a"])] * 11, Grade(missed=["a"], critical_missed=["a"]))
    lost = [case for case, _text in stats.critical_missed(True)]
    for bound, plain, state in ((0, True, FAIL), (1, True, PASS), (1, False, LOOK)):
        mark = Mark(
            "x",
            lambda _c: "1",
            lambda _k, c: sum(lost.count(x) for x in c),
            bound,
            False,
            number,
            plain=plain,
        )
        found = judge(mark, stats, stats, stats.cases())
        assert found.state == state
        assert ("for information" in found.value) == plain


def test_the_owner_can_turn_the_craft_false_alarms_into_information(monkeypatch, tmp_path):
    from evals.suites import craft

    monkeypatch.setattr(craft, "FALSE_ALARMS_DECIDE", False)
    assert states("craft", tmp_path, lambda a, case, run: ideal("craft", case)) == [PASS, INFO]
    assert craft.recall_name(0.10) == "recall at most 10 points below today"


def test_misses_of_arguable_weaknesses_are_listed_on_their_own(tmp_path):
    suite, cases = SUITES["craft"], few("craft")
    stats = arm()
    stats.rows = [Graded("c01-werft", 1, Grade(found=["holding"], missed=["treppe", "lippen"]))]
    lines = "\n".join(suite.details([stats], cases))
    assert "missed 1 of 1 arguable ones: c01-werft/treppe (run 1)" in lines
