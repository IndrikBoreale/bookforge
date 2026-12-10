"""Paperback PDF for KDP Print (feature 1), typeset locally with Typst; no Claude call.

Built only when the author clicks the export button. The text goes into the Typst template
(`print.typ`) as JSON data, so nothing in the book is ever evaluated as Typst markup. KDP's
inside margin depends on the page count, so the book is set twice when the first count lands
in another margin band.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pymupdf
import typst
from pydantic import BaseModel

from app.export.book import (
    LABELS,
    SCENE_BREAK,
    BookData,
    chapter_heading,
    inline_runs,
    paragraphs,
)
from app.export.typography import normalize
from app.jsonfile import JsonDoc
from app.projects import store as projects

TEMPLATE = Path(__file__).with_name("print.typ")
# KDP Print rules, checked against KDP's help pages: sources in docs/kdp-print.md
TRIMS = {
    "5x8": (5.0, 8.0),
    "5.06x7.81": (5.06, 7.81),
    "5.25x8": (5.25, 8.0),
    "5.5x8.5": (5.5, 8.5),
    "6x9": (6.0, 9.0),
}
# KDP Print, no bleed: minimum inside margin (gutter) by page count, in inches
INSIDE_MIN = ((150, 0.375), (300, 0.5), (500, 0.625), (700, 0.75), (828, 0.875))
# Added to KDP's minimum so the text never runs into the binding
INSIDE_EXTRA = 0.2
# KDP minimum without bleed: 0.25 in for top, bottom and outside
OUTSIDE, TOP, BOTTOM = 0.5, 0.6, 0.7
# Page thickness in inches (spine width = pages x thickness)
PAPER = {"white": 0.002252, "cream": 0.0025}
MIN_PAGES = 24
# Maximum for black ink; the same for every trim size in TRIMS
MAX_PAGES = {"white": 828, "cream": 776}
# KDP allows spine text only for "more than 79 pages"
SPINE_TEXT_PAGES = 80


class PrintInfo(BaseModel):
    """Result of the last paperback export, shown next to the button."""

    built_at: datetime
    file: str
    trim: str
    paper: str
    pages: int
    inside_in: float
    spine_in: float
    spine_mm: float
    # i18n codes print.<warning>: too_few_pages, too_many_pages, no_spine_text
    warnings: list[str]


info_doc = JsonDoc(lambda slug: projects.project_dir(slug) / "export" / "print.json", PrintInfo)


def inside_margin(pages: int) -> float:
    for limit, margin in INSIDE_MIN:
        if pages <= limit:
            return margin + INSIDE_EXTRA
    return INSIDE_MIN[-1][1] + INSIDE_EXTRA


def _runs(text: str, lang: str) -> list[dict]:
    return [
        {"text": part, "bold": bold, "italic": italic}
        for part, bold, italic in inline_runs(normalize(text, lang))
    ]


def _paras(texts: list[str], lang: str) -> list:
    return ["scene" if t == SCENE_BREAK else _runs(t, lang) for t in texts]


def book_json(book: BookData, inside: float) -> dict:
    project = book.project
    info = project.book
    lang = project.language
    labels = LABELS[lang]
    width, height = TRIMS[info.print.trim]
    year = info.copyright_year or datetime.now(UTC).year
    copyright_lines = [
        labels["copyright"].format(year=year, author=info.author).strip(),
        labels["rights"],
        *(normalize(line.strip(), lang) for line in info.imprint.splitlines() if line.strip()),
    ]

    def section(key: str, texts: list[str]) -> dict:
        return {"heading": labels[key], "paras": _paras(texts, lang)}

    front = [section(key, texts) for key, texts in book.front_matter]
    back = [section(key, texts) for key, texts in book.back_matter]
    if book.blurb.strip() and book.blurb_placement in ("front", "back"):
        blurb = section("about_book", paragraphs(book.blurb))
        (front if book.blurb_placement == "front" else back).append(blurb)
    for key in ("acknowledgements", "about_author"):
        text = getattr(info, key)
        if text.strip():
            back.append(section(key, paragraphs(text)))
    chapters = []
    for chapter in book.chapters:
        label, title = chapter_heading(lang, chapter)
        chapters.append(
            {
                "label": label,
                "title": normalize(title, lang) if title else "",
                "paras": _paras(paragraphs(chapter.content), lang),
            }
        )
    return {
        "title": normalize(project.title, lang),
        "subtitle": normalize(info.subtitle, lang) if info.subtitle else "",
        "author": info.author,
        "lang": lang,
        "copyright": copyright_lines,
        "front": front,
        "chapters": chapters,
        "back": back,
        "settings": {
            "width": width,
            "height": height,
            "font_size": info.print.font_size,
            "inside": inside,
            "outside": OUTSIDE,
            "top": TOP,
            "bottom": BOTTOM,
        },
    }


def _compile(book: BookData, inside: float) -> tuple[bytes, int]:
    data = json.dumps(book_json(book, inside), ensure_ascii=False)
    pdf = typst.compile(TEMPLATE.read_bytes(), format="pdf", sys_inputs={"book": data})
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return pdf, doc.page_count


def build(book: BookData, path: Path) -> PrintInfo:
    settings = book.project.book.print
    inside = inside_margin(0)
    pdf, pages = _compile(book, inside)
    if inside_margin(pages) != inside:
        inside = inside_margin(pages)
        pdf, pages = _compile(book, inside)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf)
    warnings = []
    if pages < MIN_PAGES:
        warnings.append("too_few_pages")
    if pages > MAX_PAGES[settings.paper]:
        warnings.append("too_many_pages")
    if pages < SPINE_TEXT_PAGES:
        warnings.append("no_spine_text")
    spine = pages * PAPER[settings.paper]
    result = PrintInfo(
        built_at=datetime.now(UTC),
        file=path.name,
        trim=settings.trim,
        paper=settings.paper,
        pages=pages,
        inside_in=inside,
        spine_in=round(spine, 3),
        spine_mm=round(spine * 25.4, 1),
        warnings=warnings,
    )
    info_doc.save(book.project.slug, result)
    return result


def last_info(slug: str) -> PrintInfo | None:
    projects.get_project(slug)
    return info_doc.load(slug)
