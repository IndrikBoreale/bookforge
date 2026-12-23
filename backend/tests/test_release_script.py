"""scripts/release.py: only green commits of main are released, and the light check of a release
PR accepts nothing but a release. Uses a temporary git repository and a fake of GitHub."""

import re
import subprocess

import pytest
import yaml

from tests.helpers.release_project import SCRIPTS, START, make_project


@pytest.fixture
def project(tmp_path, monkeypatch):
    return make_project(tmp_path, monkeypatch)


def test_a_release_from_the_first_pr_to_the_tag(project):
    assert project.release(project.merge("release:minor")) == 0
    assert project.open_pr["title"] == "Release v1.1.0"
    assert "### Features\n\n- Change 2 (PR #2)\n" in project.pr_file("CHANGELOG.md")
    assert "tags/v1.1.0" not in project.remote()

    released = project.merge_release()
    assert project.release(released) == 0
    assert project.remote()["tags/v1.1.0"] == project.remote()["heads/stable"] == released
    assert project.open_pr is None


def test_an_unchanged_release_pr_is_not_rebuilt(project):
    project.release(project.merge("release:patch"))
    before = project.remote()["heads/release/next"]
    assert project.release(project.merge("release:none")) == 0
    assert project.published() == []
    # "Update branch" on the PR adds a merge commit; that alone changes nothing either.
    project.git("switch", "-q", "release/next")
    project.git("merge", "-q", "--no-edit", "origin/main")
    project.git("push", "-q", "origin", "release/next")
    assert project.remote()["heads/release/next"] != before
    assert project.release(project.git("rev-parse", "main")) == 0
    assert project.published() == []
    project.release(project.merge("release:patch"))
    assert "- Change 4 (PR #4)" in project.pr_file("CHANGELOG.md")


def test_a_release_pr_with_a_conflict_is_rebuilt(project):
    project.release(project.merge("release:patch"))
    text = START["finetune/pyproject.toml"].replace('"1.0.0"\n', '"1.0.0"  # changed\n')
    project.release(project.merge("release:none", files={"finetune/pyproject.toml": text}))
    assert '"1.0.1"  # changed' in project.pr_file("finetune/pyproject.toml")


def test_a_pr_merged_after_the_last_rebuild_is_in_the_next_release(project):
    project.release(project.merge("release:patch"))
    project.merge("release:patch")  # its own release run never happened
    project.release(project.merge_release())
    assert project.open_pr["title"] == "Release v1.0.2"
    changelog = project.pr_file("CHANGELOG.md")
    assert changelog.count("(PR #3)") == changelog.count("(PR #2)") == 1


def test_only_release_none_makes_no_release(project):
    assert project.release(project.merge("release:none")) == 0
    assert project.published() == []
    project.release(project.merge("release:patch"))
    project.prs[-1]["labels"] = [{"name": "release:none"}]
    project.release(project.git("rev-parse", "origin/main"))
    assert project.open_pr is None
    assert "heads/release/next" not in project.remote()


def test_the_first_release_is_1_0_0(project):
    project.git("push", "-q", "origin", ":refs/tags/v1.0.0", ":stable")
    project.git("tag", "-d", "v1.0.0")
    project.git("fetch", "-q", "--prune", "origin")
    files = {path: text.replace("1.0.0", "0.9.0") for path, text in START.items()}
    files["CHANGELOG.md"] = START["CHANGELOG.md"].split("## 1.0.0")[0]
    project.release(project.merge(files=files))
    assert project.open_pr["title"] == "Release v1.0.0"
    assert "### Other changes\n\n- Change 2 (PR #2)" in project.pr_file("CHANGELOG.md")


def test_two_quick_merges_rebuild_the_release_pr_only_from_the_second(project):
    first, second = project.merge("release:patch"), project.merge("release:minor")
    assert project.release(first) == 0
    assert project.published() == []  # main has moved on: no rebuild from the old commit
    project.release(second)
    built = project.remote()["heads/release/next"]
    assert project.release(first) == 0
    assert project.published() == []
    assert project.remote()["heads/release/next"] == built
    assert project.open_pr["title"] == "Release v1.1.0"


@pytest.mark.parametrize("finished", ["own run late", "own run dropped"])
def test_a_release_commit_between_quick_merges_is_tagged_itself(project, finished):
    project.release(project.merge("release:patch"))
    released, newer = project.merge_release(), project.merge("release:minor")
    project.release(newer)
    if finished == "own run late":
        project.release(released)
        assert project.published() == []
    assert project.remote()["tags/v1.0.1"] == project.remote()["heads/stable"] == released
    assert project.open_pr["title"] == "Release v1.1.0"


def test_a_red_release_commit_leaves_the_tag_to_the_next_green_one(project):
    project.release(project.merge("release:patch"))
    red, still_red = project.merge_release(ci="failure"), project.merge(ci="failure")
    before = project.remote()
    assert project.release(red) == project.release(still_red) == 1
    assert project.published() == []
    assert project.remote() == before

    fixed = project.merge("release:patch")
    project.release(fixed)
    assert project.remote()["tags/v1.0.1"] == project.remote()["heads/stable"] == fixed
    assert project.open_pr["title"] == "Release v1.0.2"


def test_nothing_is_released_without_a_complete_green_push_run(project, capsys):
    project.release(project.merge("release:patch"))
    sha, before = project.merge_release(ci=None), project.remote()
    for runs in [
        [],
        [{"conclusion": "failure"}],
        [{"conclusion": "cancelled"}],
        [{"conclusion": None, "status": "in_progress"}],  # also a re-run after a green attempt
        [{"conclusion": "failure"}, {"conclusion": "success"}],
        [{"event": "pull_request"}],
        [{"head_branch": "topic"}],
        [{"head_repository": {"full_name": "someone/bookforge"}}],
        [{"head_repository": None}],
    ]:
        project.ci.pop(sha, None)
        for run in runs:
            project.run_ci(sha, **run)
        assert project.release(sha) == 1, runs
        assert "Refused: CI for the push" in capsys.readouterr().out
        assert project.published() == []
    assert project.remote() == before


def test_a_commit_that_is_not_on_main_is_refused(project, capsys):
    project.git("switch", "-q", "-c", "topic")
    project.write({"x.txt": "x\n"})
    sha = project.commit("Topic")
    project.run_ci(sha)
    assert project.release(sha) == 1
    assert "not on main" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="not a commit id"):
        project.release("main")


def test_two_runs_in_reverse_order_give_the_same_result(project):
    project.release(project.merge("release:patch"))
    released, newer = project.merge_release(), project.merge("release:minor")
    project.release(newer)
    assert project.remote()["tags/v1.0.1"] == project.remote()["heads/stable"] == released
    after = project.remote()
    # The run of the older commit comes last: the tag, the GitHub Release and the PR exist.
    assert project.release(released) == 0
    assert project.published() == []
    assert project.remote() == after

    project.release(project.merge_release())
    newest = project.remote()
    for old in (newer, released):
        assert project.release(old) == 0
        assert project.published() == []
        assert project.remote() == newest


def test_the_next_run_adds_a_github_release_that_failed_after_its_tag(project):
    project.release(project.merge("release:patch"))
    released = project.merge_release()
    project.fail_on = "gh release create"
    with pytest.raises(subprocess.CalledProcessError):
        project.release(released)
    assert project.remote()["tags/v1.0.1"] == released
    assert "v1.0.1" not in project.github_releases

    project.fail_on = ""
    assert project.release(project.merge("release:none")) == 0
    assert "- Change 2 (PR #2)" in project.github_releases["v1.0.1"]
    assert not any("refs/tags" in cmd for cmd in project.commands)
    assert project.remote()["heads/stable"] == released


def test_a_draft_for_an_old_commit_is_not_pushed(project):
    old = project.merge("release:patch")

    def merge_another() -> None:
        project.git("stash", "-q")
        project.newer = project.merge("release:minor")
        project.git("switch", "-q", "--detach", old)
        project.git("stash", "pop", "-q")

    project.after_draft = merge_another
    assert project.release(old) == 0
    assert project.published() == []


def test_a_draft_for_an_old_plan_is_not_pushed(project, capsys):
    sha = project.merge("release:patch")
    minor = [{"name": "release:minor"}]
    project.after_draft = lambda: project.prs[-1].update(labels=minor)
    assert project.release(sha) == 1
    assert "the plan changed" in capsys.readouterr().out
    assert project.published() == []


def test_only_the_files_of_a_release_are_pushed(project, capsys):
    sha = project.merge("release:patch")
    extra = {"file2.txt": "changed\n", "new.txt": "new\n"}
    project.after_draft = lambda: (project.write(extra), project.git("add", "-A"))
    assert project.release(sha) == 0
    project.git("fetch", "-q", "origin")
    changed = project.git("diff", "--name-only", "origin/main", "origin/release/next")
    assert set(changed.splitlines()) == set(START)

    project.git("reset", "-q", "--hard")
    before = project.remote()["heads/release/next"]
    anyio = ("backend/uv.lock", 'anyio"\nversion = "1.0.0"', 'anyio"\nversion = "1.0.1"')
    project.after_draft = lambda: project.replace(*anyio)
    assert project.release(project.merge("release:minor")) == 1
    assert "more than the release" in capsys.readouterr().out
    assert project.remote()["heads/release/next"] == before


def test_a_dry_run_prints_the_commands_and_changes_nothing(project, capsys):
    project.release(project.merge("release:patch"))
    project.merge_release()
    sha, before = project.merge("release:minor"), project.remote()
    capsys.readouterr()
    project.commands.clear()
    assert project.plan(sha)["act"] == "true"
    out = capsys.readouterr().out
    assert "tag: v1.0.1" in out
    assert "## 1.1.0 (" in out
    for command in ("uv lock", "gh release create v1.0.1", "git push --force", "gh pr create"):
        assert f"+ {command}" in out
    assert project.commands == []
    assert project.remote() == before
    assert project.git("status", "--porcelain") == ""


def test_a_new_release_pr_is_pushed_twice_so_that_its_checks_start(project):
    project.release(project.merge("release:patch"))
    created = [cmd.split(" --")[0] for cmd in project.published()]
    assert created == ["git push", "gh pr create", "git push"]
    project.git("switch", "-q", "--detach", "origin/release/next")
    assert project.git("rev-parse", "HEAD^") == project.git("rev-parse", "origin/main")
    assert only_release(project)
    project.release(project.merge("release:patch"))
    updated = [cmd.split(" --")[0] for cmd in project.published()]
    assert updated == ["git push", "gh pr edit 50"]


def test_without_the_deploy_key_only_stable_is_missing(project, capsys):
    project.env.setenv("DEPLOY_REMOTE", "")
    project.release(project.merge("release:patch"))
    assert len(project.published()) == 2  # no second push, it would start no checks
    released = project.merge_release()
    old = project.remote()["heads/stable"]
    assert project.release(project.merge("release:patch")) == 1
    assert "STABLE_DEPLOY_KEY is missing" in capsys.readouterr().out
    assert project.remote()["tags/v1.0.1"] == released
    assert project.remote()["heads/stable"] == old
    assert project.open_pr["title"] == "Release v1.0.2"


def test_only_the_last_step_of_the_workflow_gets_the_key_or_a_token():
    text = (SCRIPTS.parent / ".github/workflows/release.yml").read_text("utf-8")
    workflow = yaml.safe_load(text)
    jobs = workflow["jobs"]
    assert set(jobs["plan"]["permissions"].values()) == {"read"}
    *before, last = jobs["release"]["steps"]
    assert "secrets.STABLE_DEPLOY_KEY" in str(last)
    rest = [{**workflow, "jobs": {}}, {**jobs["release"], "steps": []}, *before]
    assert not re.search(r"secrets\.|github\.token|GITHUB_TOKEN|GH_TOKEN", str(rest))
    assert "secrets." not in str(jobs["plan"])
    assert "GITHUB_ENV" not in text
    # These actions take the workflow's token by default; checkout needs it, but keeps it not.
    for step in [*jobs["plan"]["steps"], *before]:
        action = step.get("uses", "").split("@")[0]
        if action == "actions/checkout":
            assert step["with"]["persist-credentials"] is False
        elif action:
            token = "github-token" if action == "astral-sh/setup-uv" else "token"
            assert step["with"][token] == ""


def only_release(project) -> bool:
    return project.script.main(["only-release", "origin/main", "HEAD"]) == 0


def test_the_light_check_accepts_a_release_pr_also_behind_main(project):
    project.release(project.merge("release:patch"))
    project.git("switch", "-q", "release/next")
    assert only_release(project)
    project.merge("release:none")
    project.git("switch", "-q", "release/next")
    assert only_release(project)
    project.git("merge", "-q", "--no-edit", "origin/main")  # "Update branch"
    assert only_release(project)


def test_the_light_check_refuses_anything_else(project):
    project.release(project.merge("release:patch"))
    for path, old, new in [
        ("backend/uv.lock", 'anyio"\nversion = "1.0.0"', 'anyio"\nversion = "1.0.1"'),
        ("frontend/package-lock.json", '"version": "1.0.0"', '"version": "1.0.1"'),
        ("frontend/package.json", '"version"', '"scripts": {},\n  "version"'),
        ("backend/pyproject.toml", '"1.0.1"', '"1.0.2"'),
        ("CHANGELOG.md", "- Start (PR #1)", "- Other (PR #1)"),
        ("CHANGELOG.md", "- Change 2 (PR #2)", "- Change 2 (PR #2)\n\nMore text"),
        ("CHANGELOG.md", "## 1.0.1", "## 1.0.1 (2026-01-02)\n\n- X (PR #9)\n\n## 1.0.1"),
        ("CHANGELOG.md", "# Changelog", "# Changes"),
        ("scripts/release.py", "", "exit(0)\n"),
        ("scripts/release_base.py", "", "exit(0)\n"),
    ]:
        project.git("switch", "-q", "--detach", "origin/release/next")
        if old:
            project.replace(path, old, new)
        else:
            project.write({path: new})
        project.commit("More")
        assert not only_release(project), (path, new)


def test_the_light_check_refuses_a_lower_version_and_an_empty_difference(project):
    project.release(project.merge("release:patch"))
    project.merge_release()
    project.git("switch", "-q", "-c", "back", "v1.0.0")
    assert not only_release(project)
    project.git("switch", "-q", "--detach", "origin/main")
    assert not only_release(project)
