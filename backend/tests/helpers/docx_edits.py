"""Edits an exported Word file the way Word does with "Track changes" on (editor import tests).

The offline e2e spec 15-editor-import runs it as a script, so it needs runtime dependencies only:
`python -m tests.helpers.docx_edits` reads {"docx": <base64>, "edits": [[method, *args], ...]}
from stdin and writes the edited file to stdout.
"""

import base64
import copy
import io
import json
import sys
import zipfile

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def _w(tag: str) -> str:
    return f"{{{W}}}{tag}"


def _change(kind: str, ident: int) -> etree._Element:
    el = etree.Element(_w(kind))
    el.set(_w("id"), str(ident))
    el.set(_w("author"), "Lektorin")
    el.set(_w("date"), "2026-12-10T10:00:00Z")
    return el


class DocxEditor:
    def __init__(self, data: bytes):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.files = {name: archive.read(name) for name in archive.namelist()}
        self.root = etree.fromstring(self.files["word/document.xml"])
        self.ids = 100
        self.comments: list[tuple[str, str]] = []

    def _next(self) -> int:
        self.ids += 1
        return self.ids

    def _para(self, contains: str):
        for p in self.root.iter(_w("p")):
            if contains in "".join(t.text or "" for t in p.iter(_w("t"))):
                return p
        raise AssertionError(f"no paragraph with {contains!r}")

    def _run(self, template, text: str, deleted: bool = False):
        run = etree.Element(_w("r"))
        rpr = template.find(_w("rPr"))
        if rpr is not None:
            run.append(copy.deepcopy(rpr))
        t = etree.SubElement(run, _w("delText" if deleted else "t"))
        t.text = text
        t.set(XML_SPACE, "preserve")
        return run

    def _mark(self, p, kind: str) -> None:
        ppr = p.find(_w("pPr"))
        if ppr is None:
            ppr = etree.Element(_w("pPr"))
            p.insert(0, ppr)
        rpr = ppr.find(_w("rPr"))
        if rpr is None:
            rpr = etree.SubElement(ppr, _w("rPr"))
        rpr.append(_change(kind, self._next()))

    def replace(self, contains: str, old: str, new: str) -> None:
        """Deletes `old` and inserts `new` in its place, within one run."""
        p = self._para(contains)
        for run in p.iter(_w("r")):
            t = run.find(_w("t"))
            if t is None or old not in (t.text or ""):
                continue
            before, after = t.text.split(old, 1)
            parent = run.getparent()
            index = parent.index(run)
            deletion = _change("del", self._next())
            deletion.append(self._run(run, old, deleted=True))
            insertion = _change("ins", self._next())
            insertion.append(self._run(run, new))
            parent.remove(run)
            parts = [self._run(run, before), deletion, insertion, self._run(run, after)]
            for offset, part in enumerate(parts):
                parent.insert(index + offset, part)
            return
        raise AssertionError(f"no run with {old!r}")

    def insert_after(self, contains: str, text: str) -> None:
        """A new paragraph after the one containing `contains` (its mark is the inserted one)."""
        p = self._para(contains)
        new = copy.deepcopy(p)
        for child in list(new):
            if child.tag != _w("pPr"):
                new.remove(child)
        template = p.find(f".//{_w('r')}")
        insertion = _change("ins", self._next())
        insertion.append(self._run(template, text))
        new.append(insertion)
        self._mark(p, "ins")
        p.addnext(new)

    def delete(self, contains: str) -> None:
        """Deletes a whole paragraph, its mark included."""
        p = self._para(contains)
        for run in list(p.iter(_w("r"))):
            for t in run.iter(_w("t")):
                t.tag = _w("delText")
            parent = run.getparent()
            deletion = _change("del", self._next())
            parent.replace(run, deletion)
            deletion.append(run)
        self._mark(p, "del")

    def comment(self, contains: str, text: str) -> None:
        """A comment on the whole paragraph."""
        p = self._para(contains)
        cid = str(len(self.comments))
        start = etree.Element(_w("commentRangeStart"))
        start.set(_w("id"), cid)
        ppr = p.find(_w("pPr"))
        p.insert(1 if ppr is not None else 0, start)
        end = etree.SubElement(p, _w("commentRangeEnd"))
        end.set(_w("id"), cid)
        ref_run = etree.SubElement(p, _w("r"))
        etree.SubElement(ref_run, _w("commentReference")).set(_w("id"), cid)
        self.comments.append((cid, text))

    def save(self) -> bytes:
        self.files["word/document.xml"] = etree.tostring(self.root, xml_declaration=True)
        if self.comments:
            root = etree.Element(_w("comments"), nsmap={"w": W})
            for cid, text in self.comments:
                c = etree.SubElement(root, _w("comment"))
                c.set(_w("id"), cid)
                c.set(_w("author"), "Lektorin")
                etree.SubElement(
                    etree.SubElement(etree.SubElement(c, _w("p")), _w("r")), _w("t")
                ).text = text
            self.files["word/comments.xml"] = etree.tostring(root, xml_declaration=True)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as archive:
            for name, content in self.files.items():
                archive.writestr(name, content)
        return out.getvalue()


if __name__ == "__main__":
    job = json.loads(sys.stdin.buffer.read())
    editor = DocxEditor(base64.b64decode(job["docx"]))
    for method, *args in job["edits"]:
        getattr(editor, method)(*args)
    sys.stdout.buffer.write(editor.save())
