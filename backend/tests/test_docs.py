"""The README and the docs must match the code: every setting is documented, links resolve,
and every top-level guide in docs/ is reachable from the README. Rules: CLAUDE.md ("Code")."""

import re
from pathlib import Path

from app.config import Settings

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
LINK = re.compile(r"\]\(([^)\s]+)\)")


def config_table() -> set[str]:
    text = README.read_text("utf-8")
    section = text.split("### Configuration (`.env`)", 1)[1].split("\n#", 1)[0]
    return set(re.findall(r"^\| `([A-Z0-9_]+)` \|", section, re.MULTILINE))


def markdown_files() -> list[Path]:
    top = [ROOT / name for name in ("README.md", "CONTRIBUTING.md", "SECURITY.md")]
    return top + sorted((ROOT / "docs").rglob("*.md"))


def local_targets(path: Path) -> list[str]:
    targets = []
    for target in LINK.findall(path.read_text("utf-8")):
        if re.match(r"^[a-z]+:", target) or target.startswith("#"):
            continue
        targets.append(target.split("#", 1)[0])
    return targets


def test_every_setting_is_in_the_readme_config_table():
    settings = {name.upper() for name in Settings.model_fields}
    documented = config_table()
    assert settings - documented == set(), "add these .env variables to the README table"
    assert documented - settings == set(), "these README variables no longer exist"


def test_relative_links_resolve():
    broken = [
        f"{path.relative_to(ROOT)} -> {target}"
        for path in markdown_files()
        for target in local_targets(path)
        if not (path.parent / target).exists()
    ]
    assert broken == []


def test_every_top_level_guide_is_linked_from_the_readme():
    linked = {(ROOT / target).resolve() for target in local_targets(README)}
    guides = {path.resolve() for path in (ROOT / "docs").glob("*.md")}
    missing = sorted(path.name for path in guides - linked)
    assert missing == [], "link these docs/ guides from the README"
