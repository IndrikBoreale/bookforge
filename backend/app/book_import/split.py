"""Split the text of a finished book into chapters at its headings."""

import re
from dataclasses import dataclass, field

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
# Front and back matter of a book: its text becomes book info, not a chapter.
_MATTER = {
    "imprint": re.compile(r"^(?:impressum|copyright|imprint)\.?$", re.I),
    "acknowledgements": re.compile(r"^(?:danksagung|acknowledge?ments?)\.?$", re.I),
    "about_author": re.compile(
        r"^(?:über\s+(?:den\s+autor|die\s+autorin)|zum\s+autor|zur\s+autorin"
        r"|about\s+the\s+author)\.?$",
        re.I,
    ),
}


@dataclass
class Part:
    title: str
    text: str


@dataclass
class Split:
    parts: list[Part]
    # Short text before the first heading (title page, imprint); "" if it became a part.
    front: str = ""
    # Text under a matter heading, keyed "imprint", "acknowledgements", "about_author".
    matter: dict[str, str] = field(default_factory=dict)


def _clean(line: str) -> str:
    line = line.strip().strip("*_").strip()
    if match := _MARKDOWN.match(line):
        return match["title"].strip().strip("*_").strip()
    return line


def matter_key(line: str) -> str | None:
    """The matter section a heading line starts ("imprint", ...), or None."""
    line = _clean(line)
    if not line or len(line) > MAX_HEADING_CHARS:
        return None
    return next((key for key, pattern in _MATTER.items() if pattern.match(line)), None)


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


def split_book(text: str) -> Split:
    """Chapters in book order plus front and back matter. A heading only counts at the
    start of a paragraph; headings without text (table of contents, a part title before
    its first chapter) are dropped. Text under a matter heading (imprint, acknowledgements,
    about the author) runs to the next heading and is kept apart from the chapters."""
    lines = text.replace("\r\n", "\n").split("\n")
    front: list[str] = []
    found: list[tuple[str, list[str]]] = []
    matter: dict[str, list[str]] = {}
    target = front
    previous_blank = True
    for line in lines:
        key = matter_key(line) if previous_blank else None
        title = heading_title(line) if previous_blank and key is None else None
        if key is not None:
            target = matter.setdefault(key, [])
        elif title is not None:
            found.append((title, []))
            target = found[-1][1]
        else:
            target.append(line)
        previous_blank = not line.strip()
    sections = {k: "\n".join(v).strip() for k, v in matter.items() if "\n".join(v).strip()}
    preface = "\n".join(front).strip()
    if not found:
        # Without chapter headings a matter heading cannot be told from the story's end.
        return Split(_chunks(text))
    parts = [Part(title, "\n".join(body).strip()) for title, body in found]
    if _words(preface) >= FRONT_MATTER_WORDS:
        parts.insert(0, Part("", preface))
        preface = ""
    return Split([p for p in parts if p.text], preface, sections)


def split_chapters(text: str) -> list[Part]:
    """Only the chapters of split_book()."""
    return split_book(text).parts
