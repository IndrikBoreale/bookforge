"""Whole runs of a stage 2 suite with fakes, for the tests of the quality comparison."""

import yaml

from evals import runner
from evals.cases import load, pick
from evals.graders.matching import Grade
from evals.report import markdown
from evals.rundir import RunDir, fingerprint
from evals.scoring import (
    PASS,
    ArmStats,
    Graded,
)
from evals.suites import SUITES
from evals.workspace import open_workspace
from tests.helpers.evals import FakeClient

STAGE_2 = ["entities", "craft", "timeline", "approval"]
FEW = {
    "entities": ["c01", "e04"],
    "craft": ["c01", "c02"],
    "timeline": ["k01", "t01", "t02"],
    "approval": ["k01", "k02"],
}


def few(name: str):
    return pick(load(SUITES[name].section), FEW[name])


def answer_questions(run: RunDir, single: str = "no", read: str = "yes") -> None:
    """What the owner writes: `single` to every doubtful match, `read` to every summary."""
    path = run.path / "doubtful.yaml"
    rows = yaml.safe_load(path.read_text("utf-8"))
    for row in rows.values():
        row["answer"] = read if "marked as found" in row["said"] else single
    path.write_text(yaml.safe_dump(rows, allow_unicode=True), "utf-8")


def states(name: str, tmp_path, answer, owner=answer_questions) -> list[str]:
    """Runs a stage 2 suite on a few cases; `answer(arm, case, run)` is what Claude says. In
    the approval suite `owner` answers the questions."""
    suite, cases = SUITES[name], few(name)
    by_id = {c.id: c for c in cases}
    with open_workspace():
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
    if name == "approval" and owner is not None:
        assert PASS not in {c.state for c in result.criteria if c.name in suite.pass_marks}
        owner(run)
        with open_workspace():
            result = suite.evaluate(run, cases)
    text = markdown(run, suite, result.criteria, result, items, cases)
    assert "| Arm |" in text
    return [c.state for c in result.criteria]


def arm(*grades: Grade) -> ArmStats:
    return ArmStats("x", [Graded(f"c{n}", 1, g) for n, g in enumerate(grades)])
