"""The README and the docs must match the code: every setting is documented, links resolve,
every top-level guide in docs/ is reachable from the README, and the user guide (docs/guide/)
covers every feature spec, project tab and sidebar page. Rules: CLAUDE.md ("Docs that must
follow the code")."""

import json
import re
from pathlib import Path

from app.config import Settings
from scripts import readme_features

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
GUIDE = ROOT / "docs" / "guide"
FRONTEND = ROOT / "frontend" / "src"
LINK = re.compile(r"\]\(([^)\s]+)\)")

# Sections every guide page has, in this order (docs/guide/index.md is the overview).
GUIDE_SECTIONS = [
    "What it does",
    "Where to find it",
    "How to use it",
    "Example",
    "Tips and limits",
]
# Specs in docs/features/ that describe no user-facing feature.
INTERNAL_SPECS = {"index.md", "redesign.md", "simplify.md"}


def config_table() -> set[str]:
    text = README.read_text("utf-8")
    section = text.split("### Configuration (`.env`)", 1)[1].split("\n#", 1)[0]
    return set(re.findall(r"^\| `([A-Z0-9_]+)` \|", section, re.MULTILINE))


def markdown_files() -> list[Path]:
    top = [ROOT / name for name in ("README.md", "CONTRIBUTING.md", "SECURITY.md")]
    return top + sorted((ROOT / "docs").rglob("*.md"))


def local_targets(path: Path) -> list[str]:
    targets = []
    text = path.read_text("utf-8")
    # The README's Features list is from the last release: its links are checked as generated.
    if path == README:
        text = text.replace(readme_features.current(), "")
    # Frontmatter links (README features of a guide page) are relative to the README.
    for target in LINK.findall(readme_features.strip_frontmatter(text)):
        if re.match(r"^[a-z]+:", target) or target.startswith("#"):
            continue
        targets.append(target.split("#", 1)[0])
    return targets


def linked_files(path: Path) -> set[Path]:
    return {(path.parent / target).resolve() for target in local_targets(path)}


def readme_links() -> set[Path]:
    """What the README links to once the next release has written its Features list."""
    generated = LINK.findall(readme_features.render())
    return linked_files(README) | {(ROOT / target.split("#")[0]).resolve() for target in generated}


def guide_pages() -> list[Path]:
    return sorted(p for p in GUIDE.glob("*.md") if p.name != "index.md")


def sections(path: Path) -> dict[str, str]:
    """`## ` headings of a page with the text up to the next heading."""
    parts = re.split(r"^## (.+)$", path.read_text("utf-8"), flags=re.MULTILINE)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts), 2)}


def where_to_find_text() -> str:
    return "\n".join(sections(p).get("Where to find it", "") for p in guide_pages())


def messages(language: str) -> dict:
    """All i18n texts of a language, merged recursively like frontend/src/i18n/index.ts."""

    def merge(target: dict, source: dict) -> dict:
        for key, value in source.items():
            if isinstance(value, dict) and isinstance(target.get(key), dict):
                merge(target[key], value)
            else:
                target[key] = value
        return target

    merged: dict = {}
    for path in sorted((FRONTEND / "i18n" / language).glob("*.json")):
        merge(merged, json.loads(path.read_text("utf-8")))
    return merged


def label(language: str, key: str) -> str:
    value = messages(language)
    for part in key.split("."):
        value = value[part]
    return value


def ui_label_keys() -> dict[str, str]:
    """labelKey of every project tab (components/*Tab.tsx) and sidebar page (pages/*.tsx)."""
    keys = {}
    for path in sorted((FRONTEND / "components").glob("*Tab.tsx")):
        text = path.read_text("utf-8")
        if match := re.search(r"export const tab\b[^=]*=\s*\{.*?labelKey: '([^']+)'", text, re.S):
            keys[path.name] = match.group(1)
    for path in sorted((FRONTEND / "pages").glob("*.tsx")):
        text = path.read_text("utf-8")
        match = re.search(r"export const page\b[^=]*=\s*\{([^}]*)\}", text)
        if match and "navOrder" in match.group(1):
            keys[path.name] = re.search(r"labelKey: '([^']+)'", match.group(1)).group(1)
    return keys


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
    linked = readme_links()
    guides = {path.resolve() for path in (ROOT / "docs").glob("*.md")}
    missing = sorted(path.name for path in guides - linked)
    assert missing == [], "link these docs/ guides from the README"


def test_user_guide_is_linked_from_the_readme_and_its_index():
    assert (GUIDE / "index.md").resolve() in linked_files(README)
    linked = linked_files(GUIDE / "index.md")
    missing = sorted(p.name for p in guide_pages() if p.resolve() not in linked)
    assert missing == [], "list these guide pages in docs/guide/index.md"


def test_guide_pages_have_the_standard_sections():
    wrong = {}
    for page in guide_pages():
        found = sections(page)
        headings = [h for h in found if h in GUIDE_SECTIONS]
        empty = [h for h in headings if not found[h].strip()]
        if headings != GUIDE_SECTIONS or empty:
            wrong[page.name] = {"sections": list(found), "empty": empty}
    assert wrong == {}, f"guide pages need the sections {GUIDE_SECTIONS}, in order, not empty"


def test_every_feature_spec_has_a_guide_page():
    linked = set().union(*(linked_files(page) for page in guide_pages()))
    specs = {p for p in (ROOT / "docs" / "features").glob("*.md") if p.name not in INTERNAL_SPECS}
    missing = sorted(p.name for p in specs if p.resolve() not in linked)
    assert missing == [], "explain these features in a docs/guide/ page that links their spec"


def test_every_tab_and_sidebar_page_is_in_a_where_to_find_it_section():
    keys = ui_label_keys()
    assert "BookTab.tsx" in keys and "LibraryPage.tsx" in keys, "label parsing broke"
    text = where_to_find_text()
    missing = {
        f"{file}: {label(lang, key)!r} ({lang})"
        for file, key in keys.items()
        for lang in ("en", "de")
        if f"**{label(lang, key)}**" not in text and f"*{label(lang, key)}*" not in text
    }
    assert missing == set(), "name these tabs/pages (bold, English and German) in a guide page"


def test_every_readme_feature_links_its_guide_page():
    features = readme_features.render()
    bullets = [line for line in features.splitlines() if line.startswith("- **")]
    assert bullets, "no guide page has a readme: block"
    missing = [b.split("**")[1] for b in bullets if "](docs/guide/" not in b]
    assert missing == [], "add a [Guide](docs/guide/<page>.md) link to these README features"


def test_the_links_of_the_generated_readme_features_resolve():
    targets = LINK.findall(readme_features.render())
    broken = [
        target
        for target in targets
        if not re.match(r"^[a-z]+:|#", target) and not (ROOT / target.split("#")[0]).exists()
    ]
    assert broken == [], "fix these links in the readme: blocks of docs/guide/"


def test_the_readme_has_the_markers_of_the_features_list():
    # The release writes the list between them.
    assert readme_features.current().startswith(readme_features.START)
