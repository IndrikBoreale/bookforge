"""Assemble and export the book: DOCX for Kindle Create, Markdown, EPUB."""

import re
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from app.chapters import store as chapters
from app.export.typography import normalize
from app.projects import covers
from app.projects import store as projects
from app.projects.models import Project
from app.projects.store import project_dir, slugify
from app.prompts import load_prompts

SCENE_BREAK = "* * *"
SCENE_BREAK_RE = re.compile(r"^\s*(\*\s*\*\s*\*|\*{3,}|-{3,}|#\s*#\s*#)\s*$")
INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|__[^_]+__|\*[^*\s][^*]*\*|_[^_\s][^_]*_)")

LABELS = load_prompts("export")


@dataclass
class BookChapter:
    number: int
    title: str
    content: str


@dataclass
class BookData:
    project: Project
    chapters: list[BookChapter]
    skipped: list[int]
    # Blurb from the KDP texts (M15) as Markdown and where it goes: "none", "front", "back"
    blurb: str = ""
    blurb_placement: str = "none"
    # Appendices: (export label key, paragraphs) before the first and after the last chapter
    front_matter: list[tuple[str, list[str]]] = field(default_factory=list)
    back_matter: list[tuple[str, list[str]]] = field(default_factory=list)


def collect(slug: str) -> BookData:
    """Only approved chapters belong in the book."""
    project = projects.get_project(slug)
    included, skipped = [], []
    for chapter in chapters.list_chapters(slug):
        if chapter.status == "approved":
            content = chapters.current_content(slug, chapter.number)
            included.append(BookChapter(chapter.number, chapter.title, content))
        else:
            skipped.append(chapter.number)
    from app.appendix.service import sections
    from app.marketing.service import blurb_markdown  # late import: marketing uses this module

    placement, blurb = blurb_markdown(slug)
    from app.content_notes.service import export_section

    front, back = sections(slug)
    front = export_section(slug) + front
    return BookData(
        project=project,
        chapters=included,
        skipped=skipped,
        blurb=blurb,
        blurb_placement=placement,
        front_matter=front,
        back_matter=back,
    )


def paragraphs(content: str) -> list[str]:
    """Paragraphs; single line breaks within a paragraph become spaces."""
    result = []
    for block in re.split(r"\n\s*\n", content.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        text = " ".join(lines)
        text = re.sub(r"^#{1,6}\s+", "", text)  # Markdown headings in the text
        result.append(SCENE_BREAK if SCENE_BREAK_RE.match(text) else text)
    return result


def inline_runs(text: str) -> list[tuple[str, bool, bool]]:
    """Markdown italic and bold as (text, bold, italic)."""
    runs = []
    for part in INLINE_RE.split(text):
        if not part:
            continue
        if (part.startswith("**") and part.endswith("**")) or (
            part.startswith("__") and part.endswith("__")
        ):
            runs.append((part[2:-2], True, False))
        elif (part.startswith("*") and part.endswith("*")) or (
            part.startswith("_") and part.endswith("_")
        ):
            runs.append((part[1:-1], False, True))
        else:
            runs.append((part, False, False))
    return runs


def chapter_heading(language: str, chapter: BookChapter) -> tuple[str, str]:
    label = LABELS[language]["chapter"].format(number=chapter.number)
    return label, chapter.title.strip()


# --- DOCX ----------------------------------------------------------------


def _set_language(style, language: str) -> None:
    rpr = style.element.get_or_add_rPr()
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), {"de": "de-DE", "en": "en-US"}[language])
    rpr.append(lang)


def _styles(doc, language: str) -> None:
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Georgia"
    normal.font.size = Pt(12)
    fmt = normal.paragraph_format
    fmt.first_line_indent = Cm(0.6)
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    fmt.line_spacing = 1.2
    _set_language(normal, language)

    first = styles.add_style("Body First", 1)
    first.base_style = normal
    first.paragraph_format.first_line_indent = Cm(0)

    scene = styles.add_style("Scene Break", 1)
    scene.base_style = normal
    scene.paragraph_format.first_line_indent = Cm(0)
    scene.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    scene.paragraph_format.space_before = Pt(12)
    scene.paragraph_format.space_after = Pt(12)

    heading = styles["Heading 1"]
    heading.font.name = "Georgia"
    heading.font.size = Pt(20)
    heading.font.bold = True
    heading.paragraph_format.page_break_before = True
    heading.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.paragraph_format.first_line_indent = Cm(0)
    heading.paragraph_format.space_before = Pt(48)
    heading.paragraph_format.space_after = Pt(30)

    for name in ("Title", "Subtitle"):
        style = styles[name]
        style.font.name = "Georgia"
        style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        style.paragraph_format.first_line_indent = Cm(0)

    centered = styles.add_style("Centered", 1)
    centered.base_style = normal
    centered.paragraph_format.first_line_indent = Cm(0)
    centered.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER


def _add_text(doc, text: str, style: str):
    paragraph = doc.add_paragraph(style=style)
    for part, bold, italic in inline_runs(text):
        run = paragraph.add_run(part)
        run.bold = bold or None
        run.italic = italic or None
    return paragraph


def _add_body(doc, texts: list[str], language: str) -> None:
    first = True
    for text in texts:
        if text == SCENE_BREAK:
            doc.add_paragraph(SCENE_BREAK, style="Scene Break")
            first = True
            continue
        _add_text(doc, normalize(text, language), "Body First" if first else "Normal")
        first = False


def _add_heading(doc, *lines: str) -> None:
    paragraph = doc.add_paragraph(style="Heading 1")
    lines = [ln for ln in lines if ln]
    for i, line in enumerate(lines):
        run = paragraph.add_run(line)
        if i < len(lines) - 1:
            run.add_break(WD_BREAK.LINE)


def build_docx(book: BookData, path: Path) -> Path:
    project = book.project
    info = project.book
    lang = project.language
    labels = LABELS[lang]
    doc = Document()
    _styles(doc, lang)
    doc.core_properties.title = project.title
    doc.core_properties.author = info.author
    doc.core_properties.language = {"de": "de-DE", "en": "en-US"}[lang]

    # Title page
    doc.add_paragraph(normalize(project.title, lang), style="Title")
    if info.subtitle:
        doc.add_paragraph(normalize(info.subtitle, lang), style="Subtitle")
    if info.author:
        doc.add_paragraph(info.author, style="Centered")

    # Imprint on its own page
    year = info.copyright_year or datetime.now(UTC).year
    first_line = doc.add_paragraph(style="Centered")
    first_line.paragraph_format.page_break_before = True
    first_line.add_run(labels["copyright"].format(year=year, author=info.author).strip())
    doc.add_paragraph(labels["rights"], style="Centered")
    # Imprint line by line so addresses are preserved
    for line in info.imprint.splitlines():
        if line.strip():
            doc.add_paragraph(normalize(line.strip(), lang), style="Centered")

    if book.blurb_placement == "front":
        _add_heading(doc, labels["about_book"])
        _add_body(doc, paragraphs(book.blurb), lang)
    for key, texts in book.front_matter:
        _add_heading(doc, labels[key])
        _add_body(doc, texts, lang)

    for chapter in book.chapters:
        _add_heading(doc, *chapter_heading(lang, chapter))
        _add_body(doc, paragraphs(chapter.content), lang)

    for key, texts in book.back_matter:
        _add_heading(doc, labels[key])
        _add_body(doc, texts, lang)
    if book.blurb_placement == "back":
        _add_heading(doc, labels["about_book"])
        _add_body(doc, paragraphs(book.blurb), lang)

    for key in ("acknowledgements", "about_author"):
        text = getattr(info, key)
        if text.strip():
            _add_heading(doc, labels[key])
            _add_body(doc, paragraphs(text), lang)

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


# --- Markdown and EPUB --------------------------------------------------


def build_markdown(book: BookData, title_page: bool = True) -> str:
    project = book.project
    info = project.book
    lang = project.language
    labels = LABELS[lang]
    parts = []
    if title_page:
        parts.append(f"# {normalize(project.title, lang)}")
        if info.subtitle:
            parts.append(f"*{normalize(info.subtitle, lang)}*")
        if info.author:
            parts.append(info.author)

    def blurb_part() -> None:
        parts.append(f"# {labels['about_book']}")
        parts.extend(normalize(p, lang) for p in paragraphs(book.blurb))

    def matter(items: list[tuple[str, list[str]]]) -> None:
        for key, texts in items:
            parts.append(f"# {labels[key]}")
            parts.extend(normalize(p, lang) for p in texts)

    if book.blurb_placement == "front":
        blurb_part()
    matter(book.front_matter)
    for chapter in book.chapters:
        label, title = chapter_heading(lang, chapter)
        parts.append(f"# {label}" + (f": {title}" if title else ""))
        parts += [
            normalize(p, lang) if p != SCENE_BREAK else SCENE_BREAK
            for p in paragraphs(chapter.content)
        ]
    matter(book.back_matter)
    if book.blurb_placement == "back":
        blurb_part()
    for key in ("acknowledgements", "about_author"):
        text = getattr(info, key)
        if text.strip():
            parts.append(f"# {labels[key]}")
            parts += [normalize(p, lang) for p in paragraphs(text)]
    return "\n\n".join(parts) + "\n"


@contextmanager
def _cover_args(slug: str) -> Iterator[list[str]]:
    """Pandoc takes the cover as a file whose name says the format."""
    cover = covers.for_book(slug)
    if cover is None:
        yield []
        return
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        file = Path(folder) / f"cover{cover.suffix}"
        file.write_bytes(cover.content)
        yield [f"--epub-cover-image={file}"]


def build_epub(book: BookData, path: Path) -> Path:
    import pypandoc

    project = book.project
    # Title and author come from the metadata, not as the first chapter
    body = build_markdown(book, title_page=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _cover_args(project.slug) as cover:
        pypandoc.convert_text(
            body.replace(SCENE_BREAK, "\\* \\* \\*"),
            "epub3",
            format="markdown",
            outputfile=str(path),
            extra_args=[
                f"--metadata=title:{project.title}",
                f"--metadata=author:{project.book.author}",
                f"--metadata=lang:{'de-DE' if project.language == 'de' else 'en-US'}",
                "--split-level=1",
                *cover,
            ],
        )
    return path


_naming = Lock()
_named: set[Path] = set()


def export_path(slug: str, fmt: str) -> Path:
    """A new file for one export: another one within the same minute gets a number."""
    project = projects.get_project(slug)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    folder, base = project_dir(slug) / "export", f"{slugify(project.title)}-{stamp}"
    with _naming:
        path, number = folder / f"{base}.{fmt}", 1
        # `_named`: an export that is still being built has no file yet
        while path in _named or path.exists():
            number += 1
            path = folder / f"{base}-{number}.{fmt}"
        _named.add(path)
    return path
