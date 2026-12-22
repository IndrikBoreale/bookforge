"""Reads a Word file with tracked changes and comments (feature 2), locally and without Claude.

The document is read twice: as it was before the editor's changes (deleted text kept,
inserted text left out) and as it is after them. A paragraph mark the editor inserted only
ends a paragraph in the "after" view, a deleted mark only in the "before" view, so each view
is a plain list of paragraphs; `match.py` lines them up. Moved text counts like a deletion at
the old place and an insertion at the new one; formatting-only changes are ignored.
"""

import io
import re
import zipfile
from dataclasses import dataclass, field

from lxml import etree

from app.errors import bad_request

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
DELETED = {f"{{{W}}}del", f"{{{W}}}moveFrom"}
INSERTED = {f"{{{W}}}ins", f"{{{W}}}moveTo"}
MAX_BYTES = 30 * 1024 * 1024


@dataclass
class Run:
    text: str
    bold: bool = False
    italic: bool = False


@dataclass
class Para:
    style: str
    runs: list[Run] = field(default_factory=list)
    # IDs of the comments anchored in this paragraph
    comments: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(r.text for r in self.runs)


@dataclass
class Comment:
    id: str
    author: str
    text: str


@dataclass
class EditedDocument:
    before: list[Para]
    after: list[Para]
    comments: dict[str, Comment]
    # The file has tracked changes at all
    changed: bool
    # Text each comment is anchored to, as it reads after the changes
    quotes: dict[str, str] = field(default_factory=dict)


def _flag(rpr, name: str) -> bool:
    el = rpr.find(f"w:{name}", NS) if rpr is not None else None
    return el is not None and el.get(f"{{{W}}}val", "true") not in ("false", "0")


def _run_text(run) -> str:
    parts = []
    for el in run:
        tag = etree.QName(el).localname
        if tag in ("t", "delText"):
            parts.append(el.text or "")
        elif tag == "tab":
            parts.append("\t")
        elif tag in ("br", "cr"):
            parts.append("\n")
        elif tag == "noBreakHyphen":
            parts.append("-")
    return "".join(parts)


def _mark(p, tags: set[str]) -> bool:
    """The paragraph mark itself was inserted or deleted."""
    rpr = p.find("w:pPr/w:rPr", NS)
    return rpr is not None and any(child.tag in tags for child in rpr)


def _comments(archive: zipfile.ZipFile, parser) -> dict[str, Comment]:
    try:
        root = etree.fromstring(archive.read("word/comments.xml"), parser)
    except KeyError:
        return {}
    result = {}
    for c in root.iterfind("w:comment", NS):
        cid = c.get(f"{{{W}}}id", "")
        lines = [
            "".join(t.text or "" for t in p.iter(f"{{{W}}}t")) for p in c.iterfind(".//w:p", NS)
        ]
        text = "\n".join(line for line in lines if line.strip()).strip()
        if text:
            result[cid] = Comment(cid, c.get(f"{{{W}}}author", ""), text)
    return result


def _quotes(body) -> dict[str, str]:
    """The text between each comment's range start and end (deleted text left out)."""
    active: set[str] = set()
    quotes: dict[str, str] = {}
    for el in body.iter():
        if el.tag == f"{{{W}}}commentRangeStart":
            active.add(el.get(f"{{{W}}}id", ""))
        elif el.tag == f"{{{W}}}commentRangeEnd":
            active.discard(el.get(f"{{{W}}}id", ""))
        elif el.tag == f"{{{W}}}r" and active and not {a.tag for a in el.iterancestors()} & DELETED:
            for cid in active:
                quotes[cid] = quotes.get(cid, "") + _run_text(el)
    return {cid: plain(text) for cid, text in quotes.items()}


class _View:
    """Collects the paragraphs of one view."""

    def __init__(self) -> None:
        self.paras: list[Para] = []
        self.current: Para | None = None

    def add(self, style: str, runs: list[Run], comments: list[str]) -> None:
        if self.current is None:
            self.current = Para(style=style)
        # Joined paragraphs take the style of the one whose mark survives: the later one
        self.current.style = style
        self.current.runs += runs
        self.current.comments += [c for c in comments if c not in self.current.comments]

    def end(self) -> None:
        # Empty paragraphs carry no text to compare (a deleted paragraph leaves none)
        if self.current is not None and self.current.text.strip():
            self.paras.append(self.current)
        self.current = None


def read(data: bytes) -> EditedDocument:
    if len(data) > MAX_BYTES:
        raise bad_request("editor.too_large", max_mb=MAX_BYTES // (1024 * 1024))
    # No DTDs, entities or network access: a Word file needs none of them
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            root = etree.fromstring(archive.read("word/document.xml"), parser)
            comments = _comments(archive, parser)
    except (zipfile.BadZipFile, KeyError, etree.XMLSyntaxError):
        raise bad_request("editor.not_docx") from None
    body = root.find("w:body", NS)
    if body is None:
        raise bad_request("editor.not_docx")
    before, after = _View(), _View()
    changed = False
    for p in body.iterfind(".//w:p", NS):
        style_el = p.find("w:pPr/w:pStyle", NS)
        style = style_el.get(f"{{{W}}}val", "") if style_el is not None else ""
        ids = [c.get(f"{{{W}}}id", "") for c in p.iter(f"{{{W}}}commentRangeStart")]
        ids += [c.get(f"{{{W}}}id", "") for c in p.iter(f"{{{W}}}commentReference")]
        old: list[Run] = []
        new: list[Run] = []
        for run in p.iter(f"{{{W}}}r"):
            text = _run_text(run)
            if not text:
                continue
            rpr = run.find("w:rPr", NS)
            item = Run(text, _flag(rpr, "b"), _flag(rpr, "i"))
            ancestors = {a.tag for a in run.iterancestors()}
            if ancestors & DELETED:
                old.append(item)
                changed = True
            elif ancestors & INSERTED:
                new.append(item)
                changed = True
            else:
                old.append(item)
                new.append(item)
        before.add(style, old, [])
        after.add(style, new, ids)
        inserted, deleted = _mark(p, INSERTED), _mark(p, DELETED)
        changed = changed or inserted or deleted
        if not inserted:
            before.end()
        if not deleted:
            after.end()
    before.end()
    after.end()
    return EditedDocument(before.paras, after.paras, comments, changed, _quotes(body))


def plain(text: str) -> str:
    """Whitespace-insensitive form for comparing paragraphs."""
    return re.sub(r"\s+", " ", text).strip()
