"""The blind comparison of stage 3: pairs nobody can tell apart, ratings, and Claude's opinion."""

import json
import random
from collections import Counter

import pytest
import yaml

from evals import blind, judge, runner
from evals.blind import KEY, PAGE, RATINGS, Pair, make_pairs, read_key, score, tally
from evals.cases import load, pick
from evals.judge import Verdict
from evals.rundir import RunDir
from evals.scoring import FAIL, INCOMPLETE, LOOK, PASS
from evals.suites import SUITES
from evals.suites.base import key_of
from evals.wire import Answer
from evals.workspace import open_workspace
from tests.helpers.evals import FakeClient

SUITE = SUITES["drafts"]
TODAY, *CANDIDATES = (a.name for a in SUITE.arms)


@pytest.fixture
def finished(tmp_path) -> RunDir:
    """A run of the drafts suite whose texts name their arm."""
    run = RunDir.create(tmp_path, "drafts", {})
    cases = load("draft")
    for arm in SUITE.arms:
        for case in cases:
            text = f"Text von <{arm.name}> zu {case.id}."
            run.save(key_of(arm.name, case.id, 1), Answer("ok", text))
    with open_workspace():
        result = SUITE.evaluate(run, cases)
    assert {c.state for c in result.criteria} == {LOOK}
    return run


def rate(run: RunDir, rating, errors=lambda pair: "") -> None:
    """`rating(pair)`: the candidate against today's version."""
    rows = {}
    for pair in read_key(run.path):
        value = rating(pair)
        rows[pair.id] = {
            "text_2_is": value if pair.candidate_is == 2 else blind.FLIPPED[value],
            f"error_in_{pair.candidate_is}": errors(pair),
        }
    (run.path / RATINGS).write_text(yaml.safe_dump(rows), "utf-8")


def test_every_candidate_meets_todays_version_once_per_case_on_balanced_sides():
    cases = [f"c{n}" for n in range(12)]
    pairs = make_pairs(cases, ["a", "b", "c"], random.Random(1))
    assert len({(p.case, p.candidate) for p in pairs}) == len(pairs) == 36
    assert Counter((p.candidate, p.candidate_is) for p in pairs) == {
        (c, side): 6 for c in "abc" for side in (1, 2)
    }
    # A case comes back only in the next round
    for start in (0, 12, 24):
        assert sorted(p.case for p in pairs[start : start + 12]) == sorted(cases)


def test_the_page_names_no_model_and_the_key_does(finished):
    page = (finished.path / PAGE).read_text("utf-8")
    ratings = (finished.path / RATINGS).read_text("utf-8")
    # The texts of this test name their arm on purpose; nothing else on the page may
    clean = page.replace("Text von &lt;", "")
    for arm in SUITE.arms:
        assert f"{arm.name}&gt;" in clean
        assert arm.name not in clean.replace(f"{arm.name}&gt;", "")
        assert arm.name not in ratings
        assert arm.model not in page
    assert "Pair 16" in page
    key = json.loads((finished.path / KEY).read_text("utf-8"))
    assert {p["candidate"] for p in key["pairs"]} == set(CANDIDATES)


def test_each_side_shows_the_text_the_key_says(finished):
    page = (finished.path / PAGE).read_text("utf-8")
    for pair in read_key(finished.path):
        section = page.split(f'id="p{pair.id}"')[1].split("</section>")[0]
        first, second = section.split("<h3>Text 1</h3>")[1].split("<h3>Text 2</h3>")
        shown = {1: first, 2: second}
        assert pair.candidate in shown[pair.candidate_is]
        assert TODAY in shown[3 - pair.candidate_is]
        assert pair.case in first


def test_a_second_report_keeps_key_and_ratings(finished):
    rate(finished, lambda p: "better")
    before = [(finished.path / n).read_text("utf-8") for n in (KEY, RATINGS, PAGE)]
    with open_workspace():
        SUITE.evaluate(finished, load("draft"))
    assert [(finished.path / n).read_text("utf-8") for n in (KEY, RATINGS, PAGE)] == before


def test_nothing_is_scored_before_it_is_rated(finished):
    assert {c.state for c in score(finished.path, SUITE)} == {INCOMPLETE}


def test_the_plain_count_decides_as_in_the_spec(finished):
    """Six of eight are enough and five are not. The interval is there to read, no more."""
    numbers = {c.id: n for n, c in enumerate(load("draft"))}
    share, errors = SUITE.pass_marks
    for limit, state in ((8, PASS), (6, PASS), (5, FAIL)):

        def rating(pair: Pair, limit=limit) -> str:
            good = numbers[pair.case] < limit
            return ("better" if numbers[pair.case] % 2 else "equal") if good else "worse"

        rate(finished, rating)
        found = score(finished.path, SUITE)
        assert [(c.name, c.state) for c in found] == [(share, state), (errors, PASS)] * 2
        assert f"{limit} of 8" in found[0].value and "for information" in found[0].value


def test_one_factual_error_fails_a_candidate(finished):
    marked = read_key(finished.path)[0]
    rate(finished, lambda p: "better", lambda p: "falscher Name" if p == marked else "no")
    failed = [c for c in score(finished.path, SUITE) if c.state == FAIL]
    assert [(c.arm, c.name) for c in failed] == [(marked.candidate, SUITE.pass_marks[1])]
    assert "falscher Name" in failed[0].value
    assert all(t.today_errors == [] for t in tally(finished.path))


def gaps(tmp_path, arm: str, status: str, count: int = 3) -> RunDir:
    """A run in which `arm` has no usable text for the first `count` cases."""
    run = RunDir.create(tmp_path, "drafts", {})
    cases = load("draft")
    for a in SUITE.arms:
        for n, case in enumerate(cases):
            bad = a.name == arm and n < count
            run.save(key_of(a.name, case.id, 1), Answer(status) if bad else Answer("ok", "Text"))
    with open_workspace():
        SUITE.evaluate(run, cases)
    return run


def test_an_answer_that_never_came_counts_against_the_candidate(tmp_path):
    run = gaps(tmp_path, CANDIDATES[0], "refused")
    assert len(read_key(run.path)) == 13
    rate(run, lambda p: "better")
    found = score(run.path, SUITE)
    assert "5 of 8" in found[0].value
    assert [c.state for c in found] == [FAIL, PASS, PASS, PASS]


@pytest.mark.parametrize("status", ["refused", "truncated"])
def test_a_missing_text_of_todays_version_is_left_out_for_both(tmp_path, status):
    run = gaps(tmp_path, TODAY, status, count=2)
    assert len(read_key(run.path)) == 12
    rate(run, lambda p: "better")
    found = score(run.path, SUITE)
    assert {c.state for c in found} == {PASS}
    assert "6 of 6" in found[0].value and "without p01-imkerin" in found[0].value


def test_three_missing_texts_of_todays_version_are_too_many(tmp_path):
    run = gaps(tmp_path, TODAY, "refused", count=3)
    rate(run, lambda p: "better")
    assert {c.state for c in score(run.path, SUITE)} == {INCOMPLETE}


def test_a_text_that_came_later_joins_the_page_unless_ratings_are_there(tmp_path):
    cases = load("draft")
    for rated in (False, True):
        run = gaps(tmp_path / str(rated), TODAY, "refused", count=1)
        with open_workspace():
            SUITE.items(cases, "x")  # as `resume` does before it looks
            assert SUITE.worth_asking_again(run, cases) == [key_of(TODAY, cases[0].id, 1)]
        if rated:
            rate(run, lambda p: "better")
        run.save(key_of(TODAY, cases[0].id, 1), Answer("ok", "Text"))
        with open_workspace():
            SUITE.evaluate(run, cases)
        assert len(read_key(run.path)) == (14 if rated else 16)


def test_the_owners_error_box():
    assert [blind._error(v) for v in (None, "", "no", "-", False, " nein ")] == [""] * 6
    assert blind._error(True) == "marked"
    assert blind._error("Name falsch") == "Name falsch"


def test_passages_are_shown_in_their_chapter():
    case = pick(load("passage"), ["c01"])[0]
    sheet = SUITES["passages"].sheet(case)
    assert sheet.before.startswith("…") and sheet.after.endswith("…")
    assert "Sie trat hinaus." in dict(sheet.task)["Original passage"]


# --- Claude's opinion ------------------------------------------------------------------


def verdict(better: str) -> Verdict:
    return Verdict(better=better, errors_1=[], errors_2=[], reason="x")


@pytest.mark.parametrize(
    ("today_first", "candidate_first", "expected"),
    [
        ("2", "1", "better"),
        ("1", "2", "worse"),
        ("equal", "equal", "equal"),
        ("1", "1", "undecided"),  # always the first one: that is the position, not the text
        ("2", "2", "undecided"),
    ],
)
def test_a_preference_counts_only_if_it_survives_the_swap(today_first, candidate_first, expected):
    assert judge.opinion(verdict(today_first), verdict(candidate_first)) == expected


def test_the_judge_sees_both_orders_and_never_touches_the_score(finished, tmp_path):
    rate(finished, lambda p: "worse")
    before = score(finished.path, SUITE)
    cases = load("draft")
    with open_workspace():
        items = judge.items(finished.path, SUITE, cases, SUITE.texts(finished, cases))
    assert len(items) == 2 * 16
    assert all(i.batch and i.params["output_config"]["format"] for i in items)
    prompts = [i.params["messages"][0]["content"] for i in items[:2]]
    firsts = [p.split("## Fassung 1")[1].split("## Fassung 2")[0] for p in prompts]
    assert [TODAY in first for first in firsts] == [True, False]

    def answer(params):
        text = params["messages"][0]["content"]
        first = text.split("## Fassung 1")[1].split("## Fassung 2")[0]
        return verdict("2" if TODAY in first else "1").model_dump_json()

    run = RunDir.create(tmp_path / "j", "judge", {})
    runner.run_batches(run, items, 50, FakeClient(answer), lambda _t: None, lambda _s: None)
    text = judge.report(run, finished.path)
    assert f"| {CANDIDATES[0]} | 8 | 0 | 0 | 0 | 0 |" in text
    assert "decides nothing" in text
    assert score(finished.path, SUITE) == before
