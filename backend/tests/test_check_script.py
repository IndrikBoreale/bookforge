"""scripts/check.py: a branch runs only what it affects here, the complete suites run in CI, and
the heavy steps of several worktrees take turns. No test here starts a real check."""

import importlib
import subprocess
import sys
import time

import pytest

from tests.helpers.release_project import SCRIPTS

check = importlib.import_module("check")
check_queue = importlib.import_module("check_queue")

SMOKE = set(check.SMOKE_TESTS)
ALL = {path.name for path in (SCRIPTS.parent / "backend" / "tests").glob("test_*.py")}


def picked(*changed: str) -> set[str]:
    return set(check.backend_tests(list(changed))) - SMOKE


# --- Which backend tests run


@pytest.mark.parametrize(
    "path",
    [
        "backend/app/config.py",
        "backend/app/db.py",
        "backend/app/llm/client.py",
        "backend/tests/conftest.py",
        "backend/pyproject.toml",
        "backend/uv.lock",
        "backend/app/no_such_package/x.py",
        "scripts/check.py",
        ".github/workflows/ci.yml",
    ],
)
def test_no_change_runs_the_whole_suite(path):
    tests = set(check.backend_tests([path]))
    assert tests >= SMOKE
    assert len(tests) < len(ALL) / 4


def test_a_package_runs_its_own_tests_and_those_that_import_it():
    tests = picked("backend/app/backup/instance.py")
    assert {"test_backup_second_start.py"} <= tests
    assert tests < ALL


def test_a_changed_test_runs_itself_and_a_deleted_one_does_not():
    name = "test_check_script.py"
    assert picked(f"backend/tests/{name}", "backend/tests/test_gone.py") == {name}


def test_a_helper_runs_the_tests_that_use_it():
    tests = picked("backend/tests/helpers/release_project.py")
    assert tests >= {"test_check_script.py", "test_release_script.py"}
    assert all(name.startswith(("test_check", "test_release")) for name in tests)


def test_other_scripts_run_their_own_test():
    assert picked("scripts/review_gate.py") == {"test_review_gate.py"}
    assert picked("scripts/followup.py") == {"test_followup.py"}


def test_the_check_scripts_run_this_test():
    for path in ("scripts/check.py", "scripts/check_queue.py", "scripts/check.ps1"):
        assert "test_check_script.py" in picked(path)


# --- Which end-to-end specs run


def test_only_changed_specs_run():
    changed = ["frontend/src/App.tsx", "frontend/e2e/14-print.spec.ts", "frontend/e2e/gone.spec.ts"]
    assert check.e2e_specs(changed) == ["14-print.spec.ts"]
    assert check.e2e_specs(["frontend/src/App.tsx", "backend/app/api/books.py"]) == []


@pytest.mark.parametrize("name", ["playwright.config.ts", "e2e/fixtures.ts", "e2e/backend.mjs"])
def test_the_foundation_of_the_specs_runs_a_short_one(name):
    assert check.e2e_specs([f"frontend/{name}"]) == [check.E2E_SMOKE]


# --- What the arguments start


@pytest.fixture
def steps(monkeypatch, tmp_path):
    """The commands a run would start; none of them runs."""
    started = []

    def record(folder, cmd):
        started.append(" ".join(cmd))
        return 0, ""

    monkeypatch.setattr(check, "run_quietly", record)
    # Never the real queue: scripts/check has the turn while it runs this test.
    monkeypatch.setattr(check, "shared_git_folder", lambda: tmp_path)
    if hasattr(check.os, "nice"):
        monkeypatch.setattr(check.os, "nice", lambda _: 0)
    return started


def branch(monkeypatch, *changed: str, **areas: bool) -> None:
    every = dict.fromkeys(("backend", "docs", "frontend", "finetune", "e2e"), False) | areas
    monkeypatch.setattr(check, "changed_areas", lambda: (every, list(changed)))


def test_all_runs_every_test_with_few_processes(steps):
    assert check.main(["--all"]) == 0
    assert f"uv run pytest -q -n {check.WORKERS}" in steps
    assert "npx playwright test" in steps


def test_a_frontend_change_leaves_the_end_to_end_tests_to_ci(steps, monkeypatch, capsys):
    branch(monkeypatch, "frontend/src/App.tsx", frontend=True, e2e=True)
    assert check.main([]) == 0
    assert "npm run build" in steps
    assert not [step for step in steps if "playwright" in step]
    assert "CI runs the end-to-end tests" in capsys.readouterr().out


def test_a_changed_spec_runs_unless_told_otherwise(steps, monkeypatch):
    branch(monkeypatch, "frontend/e2e/14-print.spec.ts", frontend=True, e2e=True)
    assert check.main([]) == 0
    assert "npx playwright test 14-print.spec.ts --repeat-each=3" in steps
    steps.clear()
    assert check.main(["--no-e2e"]) == 0
    assert not [step for step in steps if "playwright" in step]


def test_single_specs_by_name(steps):
    assert check.main(["--e2e", "14-print", "09"]) == 0
    assert steps[-1] == "npx playwright test 14-print 09"
    assert not [step for step in steps if "pytest" in step]
    steps.clear()
    assert check.main(["--e2e"]) == 2
    assert check.main(["--e2e", "14-print", "--all"]) == 2
    assert steps == []


def test_a_step_that_hangs_is_stopped(monkeypatch):
    monkeypatch.setattr(check, "STEP_MINUTES", 0.01)
    began = time.monotonic()
    code, output = check.run_quietly(".", (sys.executable, "-c", "import time; time.sleep(60)"))
    assert code == 1
    assert "Stopped after" in output
    assert time.monotonic() - began < 30


# --- Taking turns

HOLD = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import check_queue
with check_queue.turn(Path(sys.argv[2]), "first"):
    print("holding", flush=True)
    sys.stdin.readline()
"""


@pytest.mark.parametrize("killed", [False, True])
def test_the_second_check_waits_until_the_first_ends_or_is_killed(
    tmp_path, monkeypatch, capsys, killed
):
    monkeypatch.setattr(check_queue, "POLL_SECONDS", 0.05)
    first = subprocess.Popen(
        [sys.executable, "-c", HOLD, str(SCRIPTS), str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert first.stdout.readline().strip() == "holding"
        polls = []

        def poll(seconds, sleep=time.sleep):
            polls.append(seconds)
            if len(polls) == 3:  # still waiting after three tries: now the first one ends
                first.kill() if killed else first.communicate("\n")
            sleep(seconds)

        monkeypatch.setattr(check_queue.time, "sleep", poll)
        with check_queue.turn(tmp_path, "second") as waited:
            assert len(polls) >= 3
            assert waited > 0
    finally:
        first.kill()
        first.wait()
    assert "second: waiting for first" in capsys.readouterr().out


def test_a_free_queue_does_not_wait(tmp_path, capsys):
    for _ in range(2):
        with check_queue.turn(tmp_path, "only"):
            pass
    assert capsys.readouterr().out == ""
