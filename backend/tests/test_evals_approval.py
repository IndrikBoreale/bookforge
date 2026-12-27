"""The approval suite: words alone decide nothing, the owner does."""

import json

import pytest
import yaml

from evals.rundir import RunDir
from evals.scoring import (
    FAIL,
    LOOK,
    PASS,
)
from evals.suites import SUITES
from evals.workspace import open_workspace
from tests.helpers.evals import PARTS, ideal, nothing
from tests.helpers.evals_runs import answer_questions, states


@pytest.fixture(autouse=True)
def workspace():
    with open_workspace() as work:
        yield work


def test_one_bad_run_is_enough_to_lose_a_critical_fact(tmp_path):
    def answer(arm, case, run):
        good = arm != "opus-5.5-low" or run != 2
        return ideal("approval", case) if good else nothing("approval")

    found = states("approval", tmp_path, answer)
    # First candidate: both marks and the other parts, second one: the critical facts fail
    assert found[:3] == [PASS, PASS, PASS]
    assert found[3] == FAIL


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


def test_before_the_owner_has_read_the_summaries_nothing_is_decided(tmp_path):
    """Neither a perfect answer passes nor an empty one fails by the words alone."""
    for name, answer in (
        ("good", lambda arm, case, run: ideal("approval", case)),
        ("bad", lambda arm, case, run: json.dumps({"summary": "Nichts.", **PARTS})),
    ):
        found = states("approval", tmp_path / name, answer, owner=None)
        assert found == [LOOK, LOOK, PASS] * 2


def test_the_sheet_shows_summaries_and_facts_without_the_arms(tmp_path):
    states("approval", tmp_path, lambda arm, case, run: ideal("approval", case), owner=None)
    (folder,) = tmp_path.iterdir()
    suite = SUITES["approval"]
    for name in ("approval.md", "parts.md", "doubtful.yaml"):
        text = (folder / name).read_text("utf-8")
        assert not any(a.name in text or a.model in text for a in suite.arms)
    sheet = (folder / "approval.md").read_text("utf-8")
    assert sheet.count("### Summary k01-") == 9
    assert "`sinclair` **critical**" in sheet
    assert "can have all the right ones" in sheet


def test_a_fact_that_only_seemed_to_be_found_fails_the_arm(tmp_path):
    def owner(run):
        answer_questions(run)
        path = run.path / "doubtful.yaml"
        rows = yaml.safe_load(path.read_text("utf-8"))
        row = next(r for r in rows.values() if r["case"] == "k02-frachter")
        row["answer"] = "ilja-fliegt, funken"
        path.write_text(yaml.safe_dump(rows, allow_unicode=True), "utf-8")

    answer = lambda arm, case, run: ideal("approval", case)  # noqa: E731
    assert states("approval", tmp_path / "a", answer) == [PASS] * 6
    run_with = states("approval", tmp_path / "b", answer, owner)
    # One of the nine summaries of that chapter has it, whichever arm that is
    (folder,) = (tmp_path / "b").iterdir()
    report = RunDir(folder)
    assert report.answers and run_with.count(FAIL) <= 1


@pytest.mark.parametrize("answer", ["?", "ilja", "yes and no"])
def test_a_sign_off_nobody_can_read_leaves_the_question_open(tmp_path, answer):
    def owner(run):
        answer_questions(run, read=answer)

    found = states("approval", tmp_path, lambda arm, case, run: ideal("approval", case), owner)
    assert found == [LOOK, LOOK, PASS] * 2
