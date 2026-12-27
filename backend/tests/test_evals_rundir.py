"""A run on disk."""

import pytest

from evals.rundir import InUse, RunDir


@pytest.fixture
def run(tmp_path) -> RunDir:
    return RunDir.create(tmp_path, "entities", {})


def test_two_processes_cannot_work_on_one_run(run):
    with run.lock(), pytest.raises(InUse), RunDir(run.path).lock():
        pass
    with RunDir(run.path).lock():
        pass


def test_a_line_cut_off_while_writing_is_skipped(run):
    run.note("start", ref="x", keys=[], at_most=1.0)
    with (run.path / "events.jsonl").open("a", encoding="utf-8") as file:
        file.write('{"event": "en')
    assert RunDir(run.path).spent() == 1.0
