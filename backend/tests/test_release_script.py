"""scripts/release.py: only green commits of main are released, and the light check of a release
PR accepts nothing but a release. The rules are tested with made-up states, without git."""

import re
from dataclasses import replace

import pytest
import yaml

from tests.helpers.release_project import (
    SCRIPTS,
    START,
    Project,
    base,
    ci_run,
    make_state,
    pull,
    release,
    released_files,
    run_plan,
)

UNFINISHED = ["queued", "in_progress", "waiting", "pending", "requested"]
GREEN, RED = "success", "failure"
FEATURE = [pull(2, "patch"), pull(3, "minor", day=5)]
PR = {"number": 50, "title": "Release v1.0.1"}


def tagged(state) -> list[str]:
    return [tag.sha for tag in release.decide(state).tags]


# --- Which commit gets the tag


@pytest.mark.parametrize("unfinished", UNFINISHED)
def test_a_version_waits_for_the_ci_of_its_release_commit(unfinished):
    state = make_state(("release", unfinished), ("feature", GREEN), prs=FEATURE, open_pr=PR)
    plan = release.decide(state)
    assert plan.tags == []
    assert plan.stable == ""
    # No proposal while the last tag is missing: it would be based on the wrong version.
    assert (plan.pr, plan.release) == ("keep", None)
    assert "v1.0.1" in plan.why

    done = replace(state, commit="release", ci=state.ci | {"release": GREEN})
    plan = release.decide(done)
    assert [tag.sha for tag in plan.tags] == ["release"]
    assert plan.stable == "release"
    # main has a newer green commit, whose own run is over: this run updates the release PR.
    assert (plan.pr, plan.release[0]) == ("rebuild", "1.1.0")


@pytest.mark.parametrize("final", [RED, "cancelled", "timed_out", "missing"])
def test_the_next_green_commit_gets_the_tag_if_the_release_commit_is_finally_red(final):
    assert tagged(make_state(("release", final), ("fix", GREEN))) == ["fix"]
    assert tagged(make_state(("release", final), ("more", RED), ("fix", GREEN))) == ["fix"]
    # A commit in between that is still running is not passed over.
    assert tagged(make_state(("release", final), ("more", "queued"), ("fix", GREEN))) == []


def test_a_release_commit_that_turns_red_late_is_settled_by_the_next_green_merge():
    state = make_state(("release", "in_progress"), ("fix", GREEN), prs=FEATURE)
    assert tagged(state) == []
    state = make_state(("release", RED), ("fix", GREEN), ("next", GREEN), prs=FEATURE)
    assert tagged(state) == ["fix"]
    assert tagged(replace(state, commit="fix")) == ["fix"]  # the manual release


def test_a_dropped_run_of_the_release_commit_is_made_up_for():
    assert tagged(make_state(("release", GREEN), ("more", GREEN))) == ["release"]
    assert tagged(make_state(("release", GREEN), ("more", "queued"), ("x", GREEN))) == ["release"]


def test_a_run_never_tags_a_commit_newer_than_its_own():
    state = make_state(("before", GREEN), ("release", GREEN), tested="before", prs=FEATURE)
    plan = release.decide(state)
    assert (plan.tags, plan.pr) == ([], "keep")


@pytest.mark.parametrize("result", [*UNFINISHED, RED, "cancelled", "missing"])
def test_nothing_happens_for_a_commit_that_is_not_green(result):
    state = make_state(("release", GREEN), ("tested", result), prs=FEATURE, stable="old")
    plan = release.decide(state)
    assert result in plan.refused
    assert (plan.tags, plan.pr, plan.stable) == ([], "keep", "")


def test_a_commit_that_is_not_on_main_is_refused():
    state = make_state(("a", GREEN), ("topic", GREEN))
    plan = release.decide(replace(state, main=["a", "last", "old"]))
    assert "not on main" in plan.refused
    with pytest.raises(SystemExit, match="not a commit id"):
        release.main(["decide", "main"])


def test_only_complete_push_runs_of_main_count(monkeypatch):
    fork = {"full_name": "someone/bookforge"}
    for runs, expected in [
        ([], "missing"),
        ([ci_run("a", GREEN)], GREEN),
        ([ci_run("a", GREEN), ci_run("a", "cancelled")], "cancelled"),
        ([ci_run("a", RED), ci_run("a", "queued")], "queued"),
        ([ci_run("a", GREEN, event="pull_request")], "missing"),
        ([ci_run("a", GREEN, head_branch="topic")], "missing"),
        ([ci_run("a", GREEN, head_repository=fork)], "missing"),
        ([ci_run("a", GREEN, head_repository=None)], "missing"),
        ([ci_run("b", GREEN)], "missing"),
        *[([ci_run("a", state)], state) for state in UNFINISHED],
    ]:
        monkeypatch.setattr(base, "gh", lambda *args, runs=runs: runs)
        assert base.ci_state("a") == expected


# --- The release PR


def test_the_next_version_follows_the_highest_label():
    for labels, version in [
        (["patch", "none"], "1.0.1"),
        (["patch", "minor"], "1.1.0"),
        (["major", "minor"], "2.0.0"),
        ([""], "1.0.1"),  # no label
    ]:
        prs = [pull(number, label) for number, label in enumerate(labels, 2)]
        assert release.decide(make_state(("a", GREEN), prs=prs)).release[0] == version
    first = make_state(("a", GREEN), prs=[pull(2, "")], tags=[], stable="")
    assert release.decide(first).release[0] == "1.0.0"


def test_a_pr_merged_after_the_last_rebuild_is_in_the_next_release():
    # #7: before v1.0.0, but not in its changelog, unlike #1.
    prs = [pull(1, "patch", day=1), pull(7, "patch", day=1), pull(8, "patch", day=3)]
    version, section = release.decide(make_state(("a", GREEN), prs=prs)).release
    assert version == "1.0.1"
    assert section.count("(PR #") == 2
    assert "- Change 7 (PR #7)\n- Change 8 (PR #8)" in section


def test_only_release_none_makes_no_release():
    state = make_state(("a", GREEN), prs=[pull(2, "none")])
    assert release.decide(state).pr == "keep"
    assert release.decide(replace(state, open_pr=PR)).pr == "close"


def test_the_release_pr_is_rebuilt_only_if_something_changes():
    state = make_state(("a", GREEN), prs=[pull(2, "patch")])
    first = release.decide(state)
    assert first.pr == "rebuild"
    version, section = first.release
    current = replace(state, open_pr=PR, branch=(version, re.sub(r"\(\d.*\)", "(old)", section)))
    assert release.decide(current).pr == "keep"
    for change in [
        {"prs": [*state.prs, pull(3, "patch")]},
        {"prs": [*state.prs, pull(3, "minor")]},
        {"merges_cleanly": False},
        {"open_pr": None},
        {"open_pr": PR | {"title": "Release v1.0.0"}},
    ]:
        assert release.decide(replace(current, **change)).pr == "rebuild", change


def test_the_release_pr_is_built_only_from_a_green_newest_commit():
    state = make_state(("a", GREEN), ("b", "queued"), tested="a", prs=FEATURE)
    assert release.decide(state).pr == "keep"
    assert release.decide(replace(state, ci={"a": GREEN, "b": RED})).pr == "keep"
    assert release.decide(replace(state, ci={"a": GREEN, "b": GREEN})).pr == "rebuild"


# --- stable, GitHub Releases and the order of runs


def test_runs_in_reverse_order_give_the_same_result():
    state = make_state(("release", GREEN), ("newer", GREEN), prs=FEATURE)
    plan = release.decide(state)
    assert (tagged(state), plan.stable, plan.pr) == (["release"], "release", "rebuild")
    after = replace(
        state,
        commit="release",
        tags=[state.tags[-1], *plan.tags],
        untagged=[],
        github_releases={*state.github_releases, "v1.0.1"},
        stable=plan.stable,
        open_pr=PR | {"title": f"Release v{plan.release[0]}"},
        branch=plan.release,
    )
    for older in ("release", "last"):
        late = release.decide(replace(after, commit=older, ci=after.ci | {"last": GREEN}))
        assert (late.tags, late.github_releases, late.stable, late.pr) == ([], [], "", "keep")


def test_a_missing_github_release_and_a_stable_left_behind_are_made_up_for():
    state = make_state(("a", GREEN), github_releases={"v0.9.0"}, stable="old")
    plan = release.decide(state)
    assert plan.tags == []
    assert [tag.name for tag in plan.github_releases] == ["v1.0.0"]
    assert plan.stable == "last"


def test_a_dry_run_prints_the_commands_and_runs_none(monkeypatch, capsys, tmp_path):
    state = make_state(("release", GREEN), ("newer", GREEN), prs=FEATURE)
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    assert run_plan(monkeypatch, state, command="decide") == (0, [])
    out = capsys.readouterr().out
    for text in (
        "## 1.1.0 (",
        "+ gh release create v1.0.1",
        "+ git push --force",
        "+ gh pr create",
    ):
        assert text in out
    assert (tmp_path / "output").read_text("utf-8") == "act=true\n"
    refused = make_state(("release", RED))
    assert run_plan(monkeypatch, refused) == run_plan(monkeypatch, refused, command="decide")
    assert run_plan(monkeypatch, refused) == (1, [])


def test_without_the_deploy_key_only_stable_is_missing(monkeypatch, capsys):
    state = make_state(("release", GREEN), prs=FEATURE)
    code, commands = run_plan(monkeypatch, state, key="")
    assert code == 1
    assert "STABLE_DEPLOY_KEY is missing" in capsys.readouterr().out
    assert commands[0] == "gh release create v1.0.1"  # with --target, which makes the tag
    # A second push would not start checks.
    assert [cmd for cmd in commands if "push" in cmd] == ["git push"]


def test_a_commit_with_more_than_the_release_is_not_pushed(monkeypatch):
    state = make_state(("a", GREEN), prs=FEATURE)
    code, commands = run_plan(monkeypatch, state, problem=1)
    assert code == 1
    assert not [cmd for cmd in commands if "push" in cmd or cmd.startswith("gh")]


def test_only_the_last_step_of_the_workflow_gets_the_key_or_a_token():
    text = (SCRIPTS.parent / ".github/workflows/release.yml").read_text("utf-8")
    workflow = yaml.safe_load(text)
    jobs = workflow["jobs"]
    assert set(jobs) == {"plan", "release"}
    assert set(jobs["plan"]["permissions"].values()) == {"read"}
    assert "secrets." not in str(jobs["plan"])
    checkout, last = jobs["release"]["steps"]
    rest = [{**workflow, "jobs": {}}, {**jobs["release"], "steps": []}, checkout]
    assert not re.search(r"secrets\.|github\.token|GITHUB_TOKEN|GH_TOKEN", str(rest))
    assert "GITHUB_ENV" not in text
    for step in (jobs["plan"]["steps"][0], checkout):
        assert step["uses"].startswith("actions/checkout@")
        assert step["with"]["persist-credentials"] is False


# --- The files of a release and the light check


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_a_release_changes_only_our_own_version(monkeypatch, tmp_path, newline):
    monkeypatch.setattr(base, "ROOT", tmp_path)
    for path, text in START.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        base.write_file(path, text.replace("\n", newline))
    section = "## 1.0.1 (2026-01-03)\n\n### Fixes\n\n- Change 2 (PR #2)\n"
    base.write_release("1.0.1", section)
    for path, text in released_files().items():
        assert base.read_file(path) == text.replace("\n", newline)
    assert base.read_file("backend/uv.lock").count("1.0.0") == 1  # anyio
    assert release.main(["check"]) == 0

    for path in ("backend/uv.lock", "frontend/package-lock.json", "frontend/package.json"):
        text = base.read_file(path)
        base.write_file(path, "1.0.0".join(text.rsplit("1.0.1", 1)))
        assert release.main(["check"]) == 1, path
        base.write_file(path, text)


def test_the_light_check_refuses_every_other_change():
    new = released_files()
    assert release.release_problem(START, new) == ""
    assert release.release_problem(new, START) == "the version is not higher"
    assert release.release_problem(START, START) == "the version is not higher"
    for path, old, changed in [
        ("backend/uv.lock", 'anyio"\nversion = "1.0.0"', 'anyio"\nversion = "1.0.1"'),
        ("backend/uv.lock", '1.0.1"\nsource', '1.0.0"\nsource'),
        ("frontend/package-lock.json", '"version": "1.0.0"', '"version": "1.0.1"'),
        ("frontend/package.json", '"version"', '"scripts": {},\n  "version"'),
        ("finetune/pyproject.toml", '"1.0.1"', '"1.0.2"'),
        ("finetune/pyproject.toml", "\n", "\r\n"),
        ("CHANGELOG.md", "- Start (PR #1)", "- Other (PR #1)"),
        ("CHANGELOG.md", "- Change 2 (PR #2)", "- Change 2 (PR #2)\n\nMore text"),
        ("CHANGELOG.md", "## 1.0.1", "## 1.0.1 (2026-01-02)\n\n- X (PR #9)\n\n## 1.0.1"),
        ("CHANGELOG.md", "# Changelog", "# Changes"),
    ]:
        assert old in new[path]
        texts = new | {path: new[path].replace(old, changed, 1)}
        assert release.release_problem(START, texts) == path, changed


def test_the_light_check_refuses_every_other_file():
    modified = ":100644 100644 aaa bbb M\0"
    release_only = "".join(f"{modified}{path}\0" for path in release.RELEASE_FILES)
    assert release.foreign_path(release_only) == ""
    # A PR that changes the scripts of the check itself never gets the light check.
    for path in ("scripts/release.py", "scripts/release_base.py", ".github/workflows/ci.yml"):
        assert release.foreign_path(f"{release_only}{modified}{path}\0") == path
    for meta in (":100644 100755 aaa bbb M", ":100644 000000 aaa 000 D", ":100644 120000 aaa b T"):
        assert release.foreign_path(f"{meta}\0CHANGELOG.md\0") == "CHANGELOG.md"


# --- With git


def test_a_complete_release(tmp_path, monkeypatch):
    project = Project(tmp_path, monkeypatch)
    first = project.merge(2, "minor")
    assert release.main(["publish", first[:10]]) == 0
    pushed = [cmd.split(" --")[0] for cmd in project.commands if re.match("git push|gh", cmd)]
    # The second push starts the checks.
    assert pushed == ["git push", "gh pr create", "git push"]
    assert project.open_pr["title"] == "Release v1.1.0"

    # The light check accepts it behind main and after "Update branch", but no other file.
    project.merge(3, "none")
    project.git("fetch", "-q", "origin")
    project.git("switch", "-q", "--detach", "origin/release/next")
    assert project.git("rev-parse", "HEAD^") == first
    assert release.main(["only-release", "origin/main", "HEAD"]) == 0
    project.git("merge", "-q", "--no-edit", "origin/main")
    assert release.main(["only-release", "origin/main", "HEAD"]) == 0
    project.commit("More", {"scripts/release_base.py": "exit(0)\n"})
    assert release.main(["only-release", "origin/main", "HEAD"]) == 1

    released = project.merge_release("in_progress")
    newer = project.merge(4, "patch")
    state = release.read_state(newer)
    assert state.main[:2] == [newer, released]
    assert [tag.sha for tag in state.untagged] == [released, newer]
    assert state.ci == {released: "in_progress", newer: GREEN}
    assert release.decide(state).tags == []

    project.ci[released] = GREEN
    assert release.main(["publish", released]) == 0
    remote = project.remote()
    assert remote["tags/v1.1.0"] == remote["heads/stable"] == released
    assert "- Change 2 (PR #2)" in project.github_releases["v1.1.0"]
    assert project.open_pr["title"] == "Release v1.1.1"  # from the newer commit
