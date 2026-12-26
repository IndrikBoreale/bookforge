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
        "<!--\nreadme:\n  - section: write\n    order: 10\n"
        f"    name: {name}\n    text: Does it.\n-->\n\n# Page\n"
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
        return base.generated_list_only("README.md", readme, head, "1.0.1", part)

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
    "text", ["'Is program #1.'", '"Is program #1."', ">-\n      Is program #1."]
)
def test_a_quoted_text_may_hold_a_number_sign(text):
    assert "– Is program #1. [Guide]" in features.render(
        {"x.md": page("x").replace("Does it.", text)}
    )


def test_a_page_needs_no_readme_comment():
    assert features.render({"x.md": "# Page\n\n<!-- note -->\n"}) == listed()


ENTRY = page("x").split("readme:\n")[1].split("-->")[0]


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        # The comment
        ("-->\n", "", "lines of their own"),
        ("-->\n\n# Page\n", "\n# Page\n\n<!--\nnote\n-->\n", "<!-- inside"),
        ("Does it.\n-->", "Does it. -->", "lines of their own"),
        ("<!--\nreadme:", "<!-- readme:", "lines of their own"),
        ("Does it.", "Draft --> text.", "--> inside"),
        ("Does it.", "Draft --!> text.", "--!> inside"),
        ("Does it.", "Draft <!-- text.", "<!-- inside"),
        # Its place
        (page("x"), page("x").replace("<!--", "---").replace("-->", "---"), "not frontmatter"),
        ("<!--", "\n<!--", "above the title"),
        ("<!--", "\ufeff<!--", "above the title"),
        ("-->\n", f"-->\n{ENTRY}-->\n", "above the title"),
        ("-->\n", f"-->\n<!--\nreadme:\n{ENTRY}-->\n", "above the title"),
        (page("x"), f"# Page\n\n{page('x')}", "below the title"),
        (page("x"), f"# Page\n\n<!-- readme:\n{ENTRY}-->\n", "below the title"),
        (page("x"), '# Page\n\n<!--\n"Readme" :\n-->\n', "below the title"),
        (page("x"), f"# Page\n\n<!--\nraedme:\n{ENTRY}-->\n", "below the title"),
        # The YAML
        ("readme:", "raedme:", "no other key"),
        ("readme:", "other: 1\nreadme:", "no other key"),
        ("readme:", f"readme:\n{ENTRY}readme:", "twice"),
        ("readme:\n", "readme:\nother:\n", "no other key"),
        ("order: 10", "order: [10", "line"),
        ("name: x", "name: 2024-13-45", "month"),
        ("Does it.", "Is program #1.", "YAML comments"),
        ("  - section", "  # - section", "YAML comments"),
        # An entry
        ("section: write", "section: writing", "unknown README section"),
        ("    text: Does it.\n", "", "text is missing"),
        ("name: x", "name: ''", "name is missing or wrong"),
        ("order: 10", "order: ten", "order is missing or wrong"),
        ("text: Does it.", "text: Does it.\n    link: x", "unknown keys"),
        ("text: Does it.", "text: Does it.\n    links:", "links is missing or wrong"),
        ("text: Does it.", "text: Does it.\n    name: y", "twice"),
        (ENTRY, "  - Does it.\n", "not a README feature"),
        (ENTRY, "", "with a list"),
    ],
)
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_a_broken_page_is_an_error_that_names_it(old, new, error, newline):
    assert old in page("x")
    broken = page("x").replace(old, new, 1).replace("\n", newline)
    with pytest.raises(ValueError, match=rf"(?s)^x\.md: .*{error}"):
        features.render({"x.md": broken})


def test_the_light_check_refuses_a_list_from_an_older_main(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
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
    assert release.main(["only-release", "main", "HEAD"]) == 0

    # main changes a guide page; CI checks the merge of the PR into it.
    git("switch", "-q", "main")
    commit({"docs/guide/a.md": page("second")})
    git("switch", "-q", "-c", "merged")
    git("merge", "-q", "--no-edit", "release/next")
    assert release.main(["only-release", "main", "HEAD"]) == 1
