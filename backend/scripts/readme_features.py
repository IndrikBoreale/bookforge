"""Writes the README's Features list from the `readme:` frontmatter of the user guide pages.

Each docs/guide/<page>.md may start with YAML frontmatter listing the README features it
explains; the list is rendered between the markers in README.md with a Guide link to the page.
A feature PR edits only its guide page: the release PR writes the list into the README
(scripts/release.py, which takes this script and the pages from main), and tests/test_docs.py
checks that it can be generated. Needs only PyYAML, no other part of the app.

    readme:
      - section: write          # key from SECTIONS below
        order: 30               # position within the section (gaps of 10 leave room)
        name: Chapter pipeline
        text: For each chapter ...
        links: "[Spec](docs/features/chapters.md)"   # optional, relative to the README

Usage, to write it by hand (in backend/): uv run python scripts/readme_features.py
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


def frontmatter(name: str, page: str) -> dict:
    page = page.replace("\r\n", "\n")
    match = FRONTMATTER.match(page)
    # A broken block would otherwise drop the page's features without a word.
    if not match and page.startswith("---"):
        raise ValueError(f"{name}: the frontmatter is not closed")
    meta = (yaml.safe_load(match.group(1)) or {}) if match else {}
    if unknown := set(meta) - {"readme"}:
        raise ValueError(f"{name}: unknown frontmatter keys {sorted(unknown)}")
    return meta


def strip_frontmatter(text: str) -> str:
    return FRONTMATTER.sub("", text.replace("\r\n", "\n"), count=1)


def guide_pages() -> dict[str, str]:
    """File name -> text of every guide page of this checkout."""
    return {path.name: path.read_text("utf-8") for path in GUIDE.glob("*.md")}


def features(pages: dict[str, str]) -> dict[str, list[tuple[int, str]]]:
    keys = {key for key, _, _ in SECTIONS}
    found: dict[str, list[tuple[int, str]]] = {key: [] for key in keys}
    for name in sorted(pages):
        for item in frontmatter(name, pages[name]).get("readme", []):
            if item["section"] not in keys:
                raise ValueError(f"{name}: unknown README section {item['section']!r}")
            parts = [f"- **{item['name']}** – {item['text'].strip()}", item.get("links")]
            parts.append(f"[Guide](docs/guide/{name})")
            found[item["section"]].append((item["order"], " ".join(p for p in parts if p)))
    return found


def render(pages: dict[str, str] | None = None) -> str:
    """The list with its markers, from the given guide pages or those of this checkout."""
    found = features(guide_pages() if pages is None else pages)
    blocks = []
    for key, heading, intro in SECTIONS:
        lines = [f"### {heading}", ""] + ([intro, ""] if intro else [])
        blocks.append("\n".join(lines + [line for _, line in sorted(found[key])]))
    return "\n\n".join([START, *blocks, END])


def current(text: str | None = None) -> str:
    """The list of a README (by default this checkout's), with "\\n" line ends."""
    text = README.read_text("utf-8") if text is None else text
    text = text.replace("\r\n", "\n")
    return text[text.index(START) : text.index(END) + len(END)]


def insert(text: str, part: str) -> str:
    """The README `text` with `part` as its list; its line ends and all else stay as they are."""
    start, end = text.index(START), text.index(END) + len(END)
    if "\r\n" in text:
        part = part.replace("\n", "\r\n")
    return text[:start] + part + text[end:]


def main() -> int:
    text = README.read_text("utf-8").replace("\r\n", "\n")
    new = insert(text, render())
    if new == text:
        print("README Features list is current.")
        return 0
    README.write_text(new, "utf-8", newline="\n")
    print("README Features list updated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
