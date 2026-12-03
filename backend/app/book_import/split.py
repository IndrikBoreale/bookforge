"""Split the text of a finished book into chapters at its headings."""

import re
from dataclasses import dataclass

# Text before the first heading shorter than this is a title page or imprint, not story.
FRONT_MATTER_WORDS = 300
# Without any heading the book is cut into parts of about this length.
CHUNK_WORDS = 4000
MAX_HEADING_CHARS = 80

_NUMBER = r"(?:\d{1,3}|[IVXLCDM]{1,7}|[^\W\d_]{2,20})"
_CHAPTER = re.compile(
    rf"^(?:kapitel|chapter|teil|part)\s+{_NUMBER}\.?(?:\s*[:.\-–—]\s*(?P<title>.+))?$",
    re.IGNORECASE,
)
_FRAME = re.compile(
    r"^(?:prolog|prologue|epilog|epilogue|vorwort|nachwort)\.?(?:\s*[:.\-–—]\s*.+)?$", re.I
)
_BARE = re.compile(r"^(?:\d{1,3}|[IVXLCDM]{1,7})\.?$")
_MARKDOWN = re.compile(r"^#{1,3}\s+(?P<title>.+)$")


@dataclass
class Part:
    title: str
    text: str


def heading_title(line: str) -> str | None:
    """The chapter title of a heading line ("" for a heading without own title), or None
    if the line is no heading."""
    line = line.strip().strip("*_").strip()
    if not line or len(line) > MAX_HEADING_CHARS:
        return None
    if match := _MARKDOWN.match(line):
        inner = match["title"].strip()
        title = heading_title(inner)
        return inner if title is None else title
    if match := _CHAPTER.match(line):
        return (match["title"] or "").strip()
    if match := _FRAME.match(line):
        return line
    if _BARE.match(line):
        return ""
    return None


def _words(text: str) -> int:
    return len(text.split())


def _chunks(text: str) -> list[Part]:
    parts: list[Part] = []
    current: list[str] = []
    count = 0
    for paragraph in re.split(r"\n\s*\n", text):
        if not paragraph.strip():
            continue
        current.append(paragraph.strip())
        count += _words(paragraph)
        if count >= CHUNK_WORDS:
            parts.append(Part("", "\n\n".join(current)))
            current, count = [], 0
    if current:
        parts.append(Part("", "\n\n".join(current)))
    return parts


def split_chapters(text: str) -> list[Part]:
    """Chapters in book order. A heading only counts at the start of a paragraph; headings
    without text (table of contents, a part title before its first chapter) are dropped."""
    lines = text.replace("\r\n", "\n").split("\n")
    front: list[str] = []
    found: list[tuple[str, list[str]]] = []
    previous_blank = True
    for line in lines:
        title = heading_title(line) if previous_blank else None
        if title is not None:
            found.append((title, []))
        elif found:
            found[-1][1].append(line)
        else:
            front.append(line)
        previous_blank = not line.strip()
    if not found:
        return _chunks(text)
    parts = [Part(title, "\n".join(body).strip()) for title, body in found]
    preface = "\n".join(front).strip()
    if _words(preface) >= FRONT_MATTER_WORDS:
        parts.insert(0, Part("", preface))
    return [p for p in parts if p.text]
