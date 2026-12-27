"""The facts grader on summaries written by hand (tests/data/evals_summaries.yaml): right ones in
several wordings, and wrong ones that deny a fact, turn it round or leave it out.

A right summary may leave something doubtful, but it must not miss a fact. What a wrong one lost
must never be found."""

from pathlib import Path

import pytest
import yaml

from evals.cases import load
from evals.graders import facts

DATA = Path(__file__).parent / "data" / "evals_summaries.yaml"
SUMMARIES = yaml.safe_load(DATA.read_text("utf-8"))
CASES = {c.id: c for c in load("approval")}
RIGHT = [(name, n) for name, rows in SUMMARIES.items() for n in range(len(rows["right"]))]
WRONG = [(name, n) for name, rows in SUMMARIES.items() for n in range(len(rows["wrong"]))]


def test_every_case_has_its_summaries():
    assert set(SUMMARIES) == set(CASES)
    for rows in SUMMARIES.values():
        assert len(rows["right"]) >= 3
        assert {w["kind"] for w in rows["wrong"]} == {"negated", "reversed", "omitted"}


@pytest.mark.parametrize(("name", "n"), RIGHT)
def test_a_right_summary_misses_no_fact(name, n):
    grade = facts.grade(CASES[name].book.approval, SUMMARIES[name]["right"][n])
    assert set(grade.missed) <= grade.doubtful_ids
    # Few enough for the owner to look at
    assert len(grade.doubtful) <= 2


@pytest.mark.parametrize(("name", "n"), WRONG)
def test_a_wrong_summary_has_none_of_what_it_lost(name, n):
    row = SUMMARIES[name]["wrong"][n]
    grade = facts.grade(CASES[name].book.approval, row["text"])
    assert row["lost"]
    assert not set(row["lost"]) & set(grade.found)
    critical = {f.id for f in CASES[name].book.approval if f.critical}
    assert set(row["lost"]) & critical <= set(grade.critical_missed)


@pytest.mark.parametrize("name", CASES)
def test_the_summary_of_another_chapter_has_almost_nothing(name):
    for other, rows in SUMMARIES.items():
        if other != name:
            for text in rows["right"]:
                assert len(facts.grade(CASES[name].book.approval, text).found) <= 1


@pytest.mark.parametrize("name", CASES)
def test_the_expected_facts_state_themselves(name):
    wanted = CASES[name].book.approval
    grade = facts.grade(wanted, "\n".join(f"- {f.fact}" for f in wanted))
    assert set(grade.missed) <= grade.doubtful_ids
