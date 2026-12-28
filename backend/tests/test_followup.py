"""scripts/followup.py: a mistake of the PR itself is fixed there, everything older is filed."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
followup = importlib.import_module("followup")


@pytest.fixture
def github(monkeypatch):
    """Records the issues instead of calling gh."""
    created = []

    def gh(*args):
        assert args[:2] == ("issue", "create"), args
        options = dict(zip(args[2::2], args[3::2], strict=True))
        options["body"] = Path(options["--body-file"]).read_text("utf-8")
        created.append(options)
        return "https://github.com/x/y/issues/7\n"

    monkeypatch.setattr(followup, "gh", gh)
    monkeypatch.setattr(followup, "add_to_pr", lambda pr, line: None)
    return created


@pytest.fixture
def file_it(tmp_path):
    body = tmp_path / "body.md"
    body.write_text("### Problem\nText is lost.", encoding="utf-8")
    base = ["--pr", "5", "--kind", "bug", "--title", "T", "--body-file", str(body)]
    return lambda *more: followup.main([*base, *more])


def test_an_older_bug_is_filed_with_its_labels(github, file_it):
    assert file_it("--origin", "older", "--class", "unsaved-input", "--fix-now") == 0
    assert github[0]["--label"] == "bug,class:unsaved-input,fix-now"
    assert github[0]["body"].startswith("**Created by:** PR #5\n**Origin:** older than this PR\n")


def test_a_bug_of_the_pr_itself_is_not_filed(github, file_it, capsys):
    assert file_it("--origin", "this-pr") == 4
    assert "fix it there" in capsys.readouterr().out
    assert github == []
    assert file_it("--origin", "this-pr", "--agreed") == 0
    assert "**Origin:** this PR\n" in github[0]["body"]


def test_the_origin_is_required(github, file_it):
    with pytest.raises(SystemExit):
        file_it()
    assert github == []
