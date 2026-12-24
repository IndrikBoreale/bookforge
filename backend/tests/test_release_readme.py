"""The README's Features list is written by the release (scripts/release.py): when the release PR
is rebuilt for it, what the light check accepts, and line ends."""

import subprocess
from dataclasses import replace

import pytest

from tests.helpers.release_project import START, base, make_state, pull, release

PR = {"number": 50, "title": "Release v1.0.1"}
features = base.generator()


def page(name: str) -> str:
    return (
        "---\nreadme:\n  - section: write\n    order: 10\n"
        f"    name: {name}\n    text: Does it.\n---\n# Page\n"
    )


def listed(*names: str) -> str:
    return features.render({f"{name}.md": page(name) for name in names})


def test_the_release_pr_is_rebuilt_when_only_the_features_list_changes():
    state = make_state(("a", "success"), prs=[pull(2, "patch")], features=listed("new"))
    version, section = release.decide(state).release
    current = replace(state, open_pr=PR, branch=(version, section), branch_features=state.features)
    assert release.decide(current).pr == "keep"
    plan = release.decide(replace(current, branch_features=listed("old")))
    assert (plan.pr, plan.why) == ("rebuild", "the README Features list changes")
    # A changed guide page alone is no release.
    nothing = replace(current, prs=[pull(2, "none")], open_pr=None, branch_features="")
    assert (release.decide(nothing).pr, release.decide(nothing).release) == ("keep", None)


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_only_the_generated_list_may_change_in_the_readme(newline):
    readme = f"# T\n\n{features.START}\nold\n{features.END}\n\nText\n".replace("\n", newline)
    part = listed("new")
    built = features.insert(readme, part)

    def accepted(head: str) -> bool:
        return base.generated_list_only("README.md", readme, head, "1.0.1", [part])

    assert features.current(built) == part
    assert built.count(newline) == built.count("\n")
    assert accepted(readme) and accepted(built)
    assert not accepted(built.replace("Does it.", "Does more."))
    assert not accepted(built.replace("Text", "Other"))
    assert not accepted(features.insert(readme, listed("other")))
    mixed = built.replace("\r\n", "\n") if newline == "\r\n" else built.replace("\n", "\r\n")
    assert not accepted(mixed)


def test_crlf_guide_pages_give_the_same_list():
    windows = {"new.md": page("new").replace("\n", "\r\n")}
    assert features.render(windows) == listed("new")


@pytest.mark.parametrize(
    "broken",
    [
        page("x").replace("\n---\n# Page", "\n# Page"),  # not closed
        page("x").replace("readme:", "raedme:"),
        page("x").replace("section: write", "section: writing"),
        page("x").replace("    text: Does it.\n", ""),
        page("x").replace("order: 10", "order: [10"),
    ],
)
def test_a_broken_readme_block_fails(broken):
    with pytest.raises(Exception, match=r"x\.md|text|line"):
        features.render({"x.md": broken})


def test_the_light_check_takes_the_list_from_main(tmp_path, monkeypatch):
    repo, clone = tmp_path / "repo", tmp_path / "ci"
    repo.mkdir()
    for name in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{name}_NAME", "Test")
        monkeypatch.setenv(f"{name}_EMAIL", "test@example.com")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setattr(base, "ROOT", repo)

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

    def commit(files: dict[str, str]) -> None:
        for path, text in files.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            base.write_file(path, text)
        git("add", "-A")
        git("commit", "-q", "-m", "change")

    git("init", "-q", "-b", "main")
    commit(START | {"docs/guide/a.md": page("first")})
    # The release commit, as push_release_pr makes it.
    git("switch", "-q", "-c", "release/next")
    section = "## 1.0.1 (2026-01-03)\n\n### Fixes\n\n- Change 2 (PR #2)"
    base.write_release("1.0.1", section, base.features_at("HEAD"))
    git("commit", "-q", "-a", "-m", "Release v1.0.1")
    assert "**first**" in base.listed_at("release/next")

    # main moves on and changes a guide page: the PR still holds the list it was built with.
    git("switch", "-q", "main")
    commit({"docs/guide/a.md": page("second")})

    # As CI checks it: a shallow clone of the merge of the PR into main.
    git("switch", "-q", "-c", "merged")
    git("merge", "-q", "--no-edit", "release/next")
    git("clone", "-q", "--depth=2", "-b", "merged", repo.as_uri(), str(clone))
    monkeypatch.setattr(base, "ROOT", clone)
    assert release.main(["only-release", "HEAD^1", "HEAD"]) == 0

    # "Update branch": main merged into the PR.
    monkeypatch.setattr(base, "ROOT", repo)
    git("switch", "-q", "release/next")
    git("merge", "-q", "--no-edit", "main")
    assert release.main(["only-release", "main", "HEAD"]) == 0
