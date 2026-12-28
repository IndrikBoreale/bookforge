"""The commands: dry by default, never on real data, and one paid run from start to end."""

import json
import os
from pathlib import Path

import anthropic
import pytest

from app.config import REPO_ROOT, get_settings
from evals import cli, runner
from evals.cases import load, pick
from evals.rundir import RunDir
from evals.workspace import (
    DUMMY_KEY,
    NoKey,
    UnsafeDataFolder,
    check_folder,
    open_workspace,
)
from tests.helpers.evals import FakeClient, ideal, message

SECRET = "sk-ant-test-secret"


@pytest.fixture
def real_data(tmp_path, monkeypatch) -> Path:
    """The configured data folder of this test, with something in it that must stay as it is."""
    folder = tmp_path / "real"
    (folder / "projects" / "novel").mkdir(parents=True)
    (folder / "projects" / "novel" / "project.yaml").write_text("title: Mine\n", "utf-8")
    monkeypatch.setenv("BOOKFORGE_DATA", str(folder))
    get_settings.cache_clear()
    return folder


@pytest.fixture
def no_sdk(monkeypatch):
    """Any use of the real client fails the test."""

    def refuse(**_kwargs):
        raise AssertionError("the SDK client was created")

    monkeypatch.setattr(anthropic, "Anthropic", refuse)


def listing(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*")}


# --- The workspace -------------------------------------------------------------------


def test_the_app_only_sees_the_throwaway_folder(real_data):
    before = listing(real_data)
    with open_workspace() as work:
        assert get_settings().bookforge_data == work.data
        assert get_settings().anthropic_api_key.get_secret_value() == DUMMY_KEY
        assert not get_settings().sync_configured
        assert real_data not in work.data.parents
        assert work.results == real_data / "evals" / "results"
    assert not work.data.exists()
    assert listing(real_data) == before
    assert os.environ["BOOKFORGE_DATA"] == str(real_data)
    assert get_settings().bookforge_data == real_data


@pytest.mark.parametrize("inside", [".", "projects", ".."])
def test_a_real_data_folder_is_refused(tmp_path, inside):
    real = tmp_path / "a" / "data"
    folder = (real / inside).resolve()
    with pytest.raises(UnsafeDataFolder):
        check_folder(folder, folder, [real])
    with pytest.raises(UnsafeDataFolder):
        check_folder(real, tmp_path / "other", [real])
    check_folder(tmp_path / "other", tmp_path / "other", [real])


def test_the_repositorys_data_folder_counts_as_real_whatever_is_configured():
    folder = REPO_ROOT / "data" / "x"
    with pytest.raises(UnsafeDataFolder):
        check_folder(folder, folder, [REPO_ROOT / "data"])


def test_a_paid_run_needs_a_key(real_data, monkeypatch, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    with pytest.raises(NoKey), open_workspace(paid=True):
        pass
    assert cli.main(["run", "craft", "--confirm"]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().out


def test_results_are_ignored_by_git():
    lines = (REPO_ROOT / ".gitignore").read_text("utf-8").splitlines()
    assert "/data/" in lines


# --- Commands ------------------------------------------------------------------------


def test_list_names_every_suite(capsys):
    assert cli.main(["list"]) == 0
    text = capsys.readouterr().out
    for name in ("cache", "json", "entities", "craft", "timeline", "approval", "drafts"):
        assert f"{name} (stage" in text


@pytest.mark.parametrize("suite", ["json", "entities", "passages"])
def test_run_without_confirm_sends_and_writes_nothing(suite, real_data, no_sdk, capsys):
    before = listing(real_data)
    assert cli.main(["run", suite]) == 0
    text = capsys.readouterr().out
    assert "dry run, no call to Claude" in text
    assert "Expected in total: $" in text and "estimates" in text
    assert listing(real_data) == before


def test_unknown_names_are_explained(capsys):
    assert cli.main(["run", "nonsense"]) == 2
    assert "entities" in capsys.readouterr().out
    assert cli.main(["run", "craft", "--only", "zzz"]) == 2


@pytest.fixture
def paid(real_data, monkeypatch):
    """A client that answers the entities suite perfectly, and a key to look for."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    monkeypatch.setattr(runner, "POLL_SECONDS", 0)
    cases = pick(load("entities"), ["c01", "c02"])

    def answer(params):
        prompt = json.dumps(params["messages"], ensure_ascii=False)
        case = next(c for c in cases if c.text[:40] in prompt)
        return ideal("entities", case)

    client = FakeClient(answer)
    monkeypatch.setattr(runner, "real_client", lambda: client)
    return client


def only_run(real_data: Path) -> RunDir:
    (folder,) = (real_data / "evals" / "results").iterdir()
    return RunDir(folder)


def test_a_paid_run_from_start_to_report(real_data, paid, capsys):
    args = ["run", "entities", "--only", "c01", "c02", "--confirm", "--limit-usd", "5"]
    assert cli.main(args) == 0
    run = only_run(real_data)
    assert len(run.answers) == 2 * 2 * 3
    report = (run.path / "report.md").read_text("utf-8")
    assert "Only some of the cases ran" in report
    assert "100.0 %" in report and "end_turn 6" in report
    assert "decides nothing (no gross loss found)" in report
    assert "Changed since" not in report
    everything = "".join(p.read_text("utf-8") for p in run.path.iterdir())
    assert SECRET not in everything + capsys.readouterr().out
    sent = len(paid.sent)
    assert cli.main(["report", str(run.path)]) == 0
    assert len(paid.sent) == sent
    # The project folder is as it was, the run is all that was added
    assert {p.name for p in real_data.iterdir()} == {"projects", "evals"}
    assert listing(real_data / "projects") == {"novel", "novel/project.yaml"}


def test_a_run_stopped_by_the_limit_goes_on_with_resume(real_data, paid, capsys):
    perfect = paid.answer
    paid.answer = lambda p: message(perfect(p), p["model"], output_tokens=p["max_tokens"])
    args = ["run", "entities", "--only", "c01", "--confirm", "--limit-usd", "0.12"]
    assert cli.main(args) == 1
    run = only_run(real_data)
    assert "Stopped before the limit" in capsys.readouterr().out
    assert 0 < len(run.answers) < 6
    assert "incomplete" in (run.path / "report.md").read_text("utf-8")
    assert cli.main(["resume", str(run.path)]) == 0  # dry: what is left
    assert "Still to send" in capsys.readouterr().out
    assert cli.main(["resume", str(run.path), "--confirm", "--limit-usd", "5"]) == 0
    assert len(only_run(real_data).answers) == 6
    assert len(paid.sent) == 6


def test_a_run_with_other_prompts_is_not_continued(real_data, paid, capsys):
    args = ["run", "entities", "--only", "c01", "--confirm", "--limit-usd", "0.12"]
    cli.main(args)
    run = only_run(real_data)
    run.meta["prompts"] = {k: "changed" for k in run.meta["prompts"]}
    run.write_json(run.path / "run.json", run.meta)
    assert cli.main(["resume", str(run.path), "--confirm"]) == 2
    assert "start a new run" in capsys.readouterr().out


def test_blind_and_judge_need_a_blind_run(real_data, paid, capsys):
    cli.main(["run", "entities", "--only", "c01", "--confirm", "--limit-usd", "5"])
    folder = str(only_run(real_data).path)
    assert cli.main(["blind", folder]) == 2
    assert cli.main(["judge", folder]) == 2


def test_doubtful_matches_are_decided_in_a_file_and_applied_by_score(real_data, paid, capsys):
    perfect = paid.answer

    def answer(params):
        text = perfect(params)
        return (
            text.replace("Gerrit Voss", "Bruder Gerrits Voss")
            if "haiku" in params["model"]
            else text
        )

    paid.answer = answer
    cli.main(["run", "entities", "--only", "c01", "--confirm", "--limit-usd", "5"])
    folder = only_run(real_data).path
    assert "3 questions wait" in capsys.readouterr().out
    # Which arm they are about could influence the answers
    report = (folder / "report.md").read_text("utf-8")
    assert "3 questions are open" in report and "Bruder Gerrits Voss" not in report
    file = folder / "doubtful.yaml"
    sent = len(paid.sent)
    file.write_text(file.read_text("utf-8").replace("answer:", "answer: yes"), "utf-8")
    assert cli.main(["score", str(folder)]) == 0
    assert "questions wait" not in capsys.readouterr().out
    assert "FAIL" not in (folder / "report.md").read_text("utf-8")
    file.write_text(file.read_text("utf-8").replace("answer: 'yes'", "answer: no"), "utf-8")
    cli.main(["score", str(folder)])
    assert "Bruder Gerrits Voss" in (folder / "report.md").read_text("utf-8")
    assert len(paid.sent) == sent


def test_resume_asks_once_more_for_a_useless_answer_of_todays_arm(real_data, paid, capsys):
    perfect, cut = paid.answer, [1]

    def answer(params):
        if "sonnet" in params["model"] and cut[0]:
            cut[0] -= 1
            return message("{", params["model"], stop="max_tokens")
        return perfect(params)

    paid.answer = answer
    cli.main(["run", "entities", "--only", "c01", "--confirm", "--limit-usd", "5"])
    folder = str(only_run(real_data).path)
    assert "no usable answer for c01-werft" in capsys.readouterr().out
    assert cli.main(["resume", folder, "--confirm", "--limit-usd", "0.01"]) == 0
    assert "would need a limit of" in capsys.readouterr().out
    assert len(paid.sent) == 6
    cut[0] = 1  # and it is no use again
    assert cli.main(["resume", folder, "--confirm", "--limit-usd", "5"]) == 0
    assert "Asked again" in capsys.readouterr().out
    assert len(paid.sent) == 7
    assert cli.main(["resume", folder, "--confirm", "--limit-usd", "5"]) == 0
    assert len(paid.sent) == 7
    assert "Asked a second time" in (Path(folder) / "report.md").read_text("utf-8")


def test_a_case_changed_after_the_run_is_noted_in_the_report(real_data, paid):
    cli.main(["run", "entities", "--only", "c01", "--confirm", "--limit-usd", "5"])
    run = only_run(real_data)
    run.meta["basis"]["cases"]["c01-werft"] = "before"
    run.write_json(run.path / "run.json", run.meta)
    cli.main(["report", str(run.path)])
    report = (run.path / "report.md").read_text("utf-8")
    assert "Changed since this run began: the cases c01-werft." in report


def test_a_run_in_use_is_left_alone(real_data, paid, capsys):
    cli.main(["run", "entities", "--only", "c01", "--confirm", "--limit-usd", "0.12"])
    run = only_run(real_data)
    sent = len(paid.sent)
    (run.path / "answers.jsonl").unlink()
    with run.lock():
        assert cli.main(["resume", str(run.path), "--confirm"]) == 1
    assert "Another process" in capsys.readouterr().out
    assert len(paid.sent) == sent


@pytest.mark.parametrize("amount", ["nan", "inf", "-1", "0", "much"])
def test_a_limit_has_to_be_an_amount(amount, capsys):
    with pytest.raises(SystemExit):
        cli.main(["run", "craft", f"--limit-usd={amount}"])


def test_the_sdk_never_repeats_a_request_by_itself(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    get_settings.cache_clear()
    assert runner.real_client().max_retries == 0


def test_a_blind_run_from_start_to_score(real_data, paid, monkeypatch, capsys):
    paid.answer = lambda params: f"Ein Text von {params['model'][-3:]}."
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    args = ["run", "drafts", "--only", "p01", "--confirm"]
    assert cli.main(args) == 0
    folder = only_run(real_data).path
    assert cli.main(["blind", str(folder)]) == 0
    assert opened and opened[0].startswith("file:")
    assert cli.main(["score", str(folder)]) == 0
    assert "decides nothing (incomplete)" in capsys.readouterr().out
    assert cli.main(["judge", str(folder)]) == 0
    assert "judge: dry run" in capsys.readouterr().out
    assert not (folder / "judge").exists()
    paid.answer = lambda params: '{"better": "1", "errors_1": [], "errors_2": [], "reason": "x"}'
    assert cli.main(["judge", str(folder), "--confirm"]) == 0
    assert "| 0 | 0 | 0 | 1 | 0 |" in (folder / "judge.md").read_text("utf-8")
