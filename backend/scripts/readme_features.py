"""Writes the README's Features list from the `readme:` frontmatter of the user guide pages.

Each docs/guide/<page>.md may start with YAML frontmatter listing the README features it
explains; the list is rendered between the markers in README.md with a Guide link to the page.
A feature PR edits only its guide page, never the README by hand; tests/test_docs.py checks
that the README is current.

    readme:
      - section: write          # key from SECTIONS below
        order: 30               # position within the section (gaps of 10 leave room)
        name: Chapter pipeline
        text: For each chapter ...
        links: "[Spec](docs/features/chapters.md)"   # optional, relative to the README

Usage (in backend/): uv run python scripts/readme_features.py
"""

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
GUIDE = ROOT / "docs" / "guide"
START = (
    "<!-- features:start (generated from the frontmatter of docs/guide/*.md by"
    " backend/scripts/readme_features.py; do not edit by hand) -->"
)
END = "<!-- features:end -->"
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)

# key, heading, intro (None: no intro line)
SECTIONS = [
    ("plan", "Plan the book",
     "Everything that Claude needs to know before the first chapter is written."),
    ("write", "Write chapter by chapter", None),
    ("check", "Check and revise",
     "Several independent checks, each with its own focus, from spelling to the reader's"
     " experience."),
    ("style", "Your style", "BookForge learns how you write and keeps getting closer to it."),
    ("publish", "Publish", None),
    ("around", "Around the work", None),
]  # fmt: skip


def frontmatter(path: Path) -> dict:
    match = FRONTMATTER.match(path.read_text("utf-8").replace("\r\n", "\n"))
    return (yaml.safe_load(match.group(1)) or {}) if match else {}


def strip_frontmatter(text: str) -> str:
    return FRONTMATTER.sub("", text.replace("\r\n", "\n"), count=1)


def features() -> dict[str, list[tuple[int, str]]]:
    keys = {key for key, _, _ in SECTIONS}
    found: dict[str, list[tuple[int, str]]] = {key: [] for key in keys}
    for page in sorted(GUIDE.glob("*.md")):
        for item in frontmatter(page).get("readme", []):
            if item["section"] not in keys:
                raise ValueError(f"{page.name}: unknown README section {item['section']!r}")
            parts = [f"- **{item['name']}** – {item['text'].strip()}", item.get("links")]
            parts.append(f"[Guide](docs/guide/{page.name})")
            found[item["section"]].append((item["order"], " ".join(p for p in parts if p)))
    return found


def render() -> str:
    found = features()
    blocks = []
    for key, heading, intro in SECTIONS:
        lines = [f"### {heading}", ""] + ([intro, ""] if intro else [])
        blocks.append("\n".join(lines + [line for _, line in sorted(found[key])]))
    return "\n\n".join([START, *blocks, END])


def current() -> str:
    text = README.read_text("utf-8").replace("\r\n", "\n")
    return text[text.index(START) : text.index(END) + len(END)]


def main() -> int:
    text = README.read_text("utf-8").replace("\r\n", "\n")
    new = text.replace(current(), render())
    if new == text:
        print("README Features list is current.")
        return 0
    README.write_text(new, "utf-8", newline="\n")
    print("README Features list updated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
