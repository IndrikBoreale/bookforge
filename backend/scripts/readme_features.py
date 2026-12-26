"""Writes the README's Features list from the `readme:` comments of the user guide pages.

Each docs/guide/<page>.md may start with one HTML comment that lists, as YAML, the README
features it explains; GitHub does not show it. Then comes the title of the page. The
list is rendered between the markers in README.md with a Guide link to the page.
A feature PR edits only its guide page: the release PR writes the list into the README
(scripts/release.py, which takes this script and the pages from main), and tests/test_docs.py
checks that it can be generated. Whatever could drop a feature without a word is an error that
names the page. Needs only PyYAML, no other part of the app.

    <!--
    readme:
      - section: write          # key from SECTIONS below
        order: 30               # position within the section (gaps of 10 leave room)
        name: Chapter pipeline
        text: For each chapter ...
        links: "[Spec](docs/features/chapters.md)"   # optional, relative to the README
    -->

    # Writing chapters

Usage, to write it by hand (in backend/): uv run python scripts/readme_features.py
"""

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
GUIDE = ROOT / "docs" / "guide"
# Found by its exact text. An older version of this script stops at a new text instead of
# writing a list from pages it cannot read, so change it together with the format of the pages.
START = (
    "<!-- features:start (generated from the readme: comments of docs/guide/*.md by"
    " backend/scripts/readme_features.py; do not edit by hand) -->"
)
END = "<!-- features:end -->"
COMMENT = re.compile(r"\A<!--\n(.*?)^-->\n", re.S | re.M)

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
# Keys of an entry; only links may be left out.
ENTRY = {"section": str, "order": int, "name": str, "text": str, "links": str}


class UniqueKeys(yaml.SafeLoader):
    """PyYAML keeps only the last of two equal keys. Here the others would be lost features."""

    def construct_mapping(self, node, deep=False):
        keys = [key.value for key, _ in node.value]
        if len(set(map(str, keys))) != len(keys):
            raise yaml.MarkedYAMLError(problem="a key is there twice", problem_mark=node.start_mark)
        return super().construct_mapping(node, deep)


def entries(name: str, page: str) -> list[dict]:
    """The README features of a guide page."""
    page = page.replace("\r\n", "\n")
    if page.startswith("---"):
        raise ValueError(f"{name}: put the readme: entries into an HTML comment, not frontmatter")
    match = COMMENT.match(page)
    if page.startswith("<!--") and not match:
        raise ValueError(f"{name}: the comment needs <!-- and --> on lines of their own")
    block, rest = (match.group(1), page[match.end() :]) if match else ("", page)
    # All that ends an HTML comment, and the start of the next one if the end is missing.
    if found := re.search(r"--!?>|<!--", block):
        raise ValueError(f"{name}: {found.group()} inside the comment breaks it")
    if not rest.lstrip("\n").startswith("# "):
        raise ValueError(f"{name}: only the readme: comment may be above the title")
    if re.search(r"^\W*readme:", rest, re.M):
        raise ValueError(f"{name}: readme: entries below the title are not read")
    if not match:
        return []
    try:
        meta = yaml.load(block, Loader=UniqueKeys)
    except yaml.YAMLError as error:
        raise ValueError(f"{name}: {error}") from error
    if (
        not isinstance(meta, dict)
        or set(meta) != {"readme"}
        or not isinstance(meta["readme"], list)
    ):
        raise ValueError(f"{name}: the comment must hold the key readme: with a list, no other key")
    for item in meta["readme"]:
        check_entry(name, item)
    return meta["readme"]


def check_entry(name: str, item: object) -> None:
    if not isinstance(item, dict):
        raise ValueError(f"{name}: not a README feature: {item!r}")
    if unknown := set(item) - set(ENTRY):
        raise ValueError(f"{name}: unknown keys {sorted(map(str, unknown))}")
    for key, kind in ENTRY.items():
        if not isinstance(item.get(key, "" if key == "links" else None), kind):
            raise ValueError(f"{name}: {key} is missing or wrong in {item}")
    if item["section"] not in {key for key, _, _ in SECTIONS}:
        raise ValueError(f"{name}: unknown README section {item['section']!r}")


def strip_entries(text: str) -> str:
    """A page without its readme: comment."""
    return COMMENT.sub("", text.replace("\r\n", "\n"), count=1)


def guide_pages() -> dict[str, str]:
    """File name -> text of every guide page of this checkout."""
    return {path.name: path.read_text("utf-8") for path in GUIDE.glob("*.md")}


def features(pages: dict[str, str]) -> dict[str, list[tuple[int, str]]]:
    found: dict[str, list[tuple[int, str]]] = {key: [] for key, _, _ in SECTIONS}
    for name in sorted(pages):
        for item in entries(name, pages[name]):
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
