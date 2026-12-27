"""The owner's answers to doubtful matches, and what a result rests on."""

import pytest
import yaml

from evals import basis, doubtful
from evals.cases import load
from evals.doubtful import FILE, Question, apply, question_id, read, write
from evals.graders.matching import Grade
from evals.report import qualify
from evals.scoring import PASS, Criterion
from evals.suites import SUITES

QUESTION = Question("c01", "brief", "Der Brief ist verbrannt.", "„der Brief: nicht verbrannt“")


def answer(folder, value) -> None:
    rows = yaml.safe_load((folder / FILE).read_text("utf-8"))
    for row in rows.values():
        row["answer"] = value
    (folder / FILE).write_text(yaml.safe_dump(rows, allow_unicode=True), "utf-8")


def test_a_question_is_asked_once_and_names_no_model(tmp_path):
    assert write(tmp_path, [QUESTION, QUESTION]) == 1
    text = (tmp_path / FILE).read_text("utf-8")
    assert text.count("Der Brief ist verbrannt.") == 1
    assert "opus" not in text and "sonnet" not in text
    assert read(tmp_path) == {QUESTION.id: ""}
    assert write(tmp_path / "x", []) == 0  # nothing to ask, no file


@pytest.mark.parametrize(
    ("value", "kept"), [(True, "yes"), ("ja", "yes"), (False, "no"), ("No ", "no"), ("?", "")]
)
def test_answers_are_read_and_kept_when_the_file_is_written_again(tmp_path, value, kept):
    write(tmp_path, [QUESTION])
    answer(tmp_path, value)
    write(tmp_path, [QUESTION])
    assert read(tmp_path) == {QUESTION.id: kept}


GRADE = Grade(
    missed=["brief", "arm"],
    doubtful=[("brief", "said"), ("arm", "said")],
    critical_missed=["brief"],
)
BRIEF, ARM = (question_id("c01", e, "said") for e in ("brief", "arm"))


def test_yes_means_found():
    grade = apply(GRADE, "c01", {BRIEF: "yes"}, reports=True)
    assert (grade.found, grade.missed, grade.critical_missed) == (["brief"], ["arm"], [])
    assert grade.doubtful == [("arm", "said")]
    assert grade.false_alarms == []


def test_no_to_everything_makes_a_report_a_false_alarm_but_not_a_summary():
    answers = {BRIEF: "no", ARM: "no"}
    grade = apply(GRADE, "c01", answers, reports=True)
    assert (grade.false_alarms, grade.doubtful, grade.found) == (["said"], [], [])
    assert apply(GRADE, "c01", answers, reports=False).false_alarms == []
    assert apply(GRADE, "c01", {BRIEF: "no"}, reports=True).false_alarms == []


def test_without_an_answer_nothing_changes():
    assert apply(GRADE, "c01", {BRIEF: ""}, reports=True) == GRADE
    assert apply(GRADE, "c02", {BRIEF: "yes"}, reports=True) == GRADE


def test_every_question_can_be_put_into_words():
    """`meaning` finds each expected item of each case."""
    for name in ("entities", "craft", "timeline", "approval"):
        suite = SUITES[name]
        for case in load(suite.section):
            section = getattr(case.book, suite.section)
            for item in getattr(section, "expected", section):
                key = item.names[0] if name == "entities" else item.id
                assert suite.meaning(case, key)


def test_a_changed_case_or_pass_mark_is_named():
    suite, cases = SUITES["craft"], load("craft")
    before = basis.of(suite, cases)
    assert basis.changes(before, basis.of(suite, cases)) == []
    other = cases[0].__class__(cases[0].id, cases[0].book, cases[0].text + " Ende.")
    assert "c01-werft" in basis.changes(before, basis.of(suite, [other, *cases[1:]]))[0]
    assert "pass marks" in basis.changes({**before, "marks": "x"}, before)[0]
    assert basis.changes(None, before)


@pytest.mark.parametrize("meta", [{"partial": True}, {"cases_from": "own"}, {"cases_from": "all"}])
def test_other_sets_of_cases_decide_nothing(meta):
    criteria = [Criterion("x", "mark", "2 of 2", PASS)]
    assert qualify(criteria, {}) == criteria
    assert qualify(criteria, meta)[0].state == f"decides nothing ({PASS})"


def test_the_file_name_is_the_one_the_report_mentions():
    assert doubtful.FILE == "doubtful.yaml"
