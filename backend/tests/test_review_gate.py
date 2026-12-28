"""scripts/review_gate.py: which PRs wait for an independent review."""

import importlib
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
gate = importlib.import_module("review_gate")

MIGRATION = "backend/app/migrations/project_db/202612281820_translation_resumed.py"
OVERVIEW = "backend/app/overview/service.py"


@pytest.mark.parametrize(
    ("files", "label", "needed"),
    [
        ([OVERVIEW, "frontend/src/useCover.ts"], "release:minor", True),  # like PR #545
        (["frontend/src/useRememberedOpen.ts"], "release:minor", True),  # like PR #547
        (["frontend/src/useBookStats.ts"], "release:none", False),  # like PR #556
        (["CHANGELOG.md", "README.md", "backend/uv.lock"], "release:none", False),  # a release PR
        ([OVERVIEW], "release:patch", False),
        ([MIGRATION], "release:patch", True),
        ([MIGRATION], "release:none", True),
        (["scripts/release_base.py"], "release:none", True),
        (["backend/app/backup/unpack.py"], "release:patch", True),
        (["backend/app/backup/unpack.py"], "release:none", False),
        (["frontend/src/useEdits.ts"], "release:patch", True),
        (["backend/app/generation/approval.py"], "release:patch", True),
        (["backend/app/config.py"], "release:patch", True),
    ],
)
def test_what_needs_a_review(files, label, needed):
    assert gate.needs_review(files, [label]) is needed
    assert gate.status(files, [label])[0] == ("pending" if needed else "success")


def test_the_label_reviewed_opens_the_gate():
    assert gate.status([MIGRATION], ["release:minor", "reviewed"])[0] == "success"


def test_a_missing_release_label_alone_does_not_hold_a_pr():
    """The label a workflow adds starts no new run: "pending" would stay for good."""
    assert gate.status(["README.md"], [])[0] == "success"
    assert gate.status([MIGRATION], [])[0] == "pending"


def test_every_reason_fits_into_a_commit_status():
    files = [MIGRATION, "scripts/release.py", "scripts/review_gate.py", "backend/app/hooks.py"]
    files += [
        "backend/app/backup/unpack.py",
        "backend/app/llm/client.py",
        "frontend/src/useLoss.ts",
    ]
    assert len(gate.status(files, ["release:minor"])[1]) <= 140


def test_every_pattern_still_finds_its_files():
    done = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", check=True)  # fmt: skip
    files = done.stdout.splitlines()
    for path, why in gate.ALWAYS + gate.BEHAVIOUR:
        assert any(re.fullmatch(path, f) for f in files), why


def test_what_the_workflow_reads_from_the_script(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["review_gate.py", "--labels=-odd,release:patch"])
    monkeypatch.setattr(sys, "stdin", [f"{MIGRATION}\n"])
    assert gate.main() == 0
    assert capsys.readouterr().out == "pending: Review, then label 'reviewed': migration\n"
