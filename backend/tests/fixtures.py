"""Self-written mini texts and helpers to build EPUB/PDF from them."""

from pathlib import Path

DE_PARAGRAPHS = [
    "Mara Lindqvist stieg die Treppe zum Leuchtturm hinauf. Der Wind riss an ihrer Jacke. "
    "Unten schlugen die Wellen gegen die schwarzen Felsen von Skarvik.",
    "„Kommst du heute Abend noch ins Dorf?“, rief Jonas von unten herauf.",
    "Sie antwortete nicht sofort. Das Licht musste vor Einbruch der Dunkelheit brennen, "
    "und die alte Linse war wieder beschlagen.",
    "„Vielleicht“, sagte sie schließlich. „Wenn das Wetter hält.“",
    "Jonas lachte und verschwand zwischen den Netzen am Hafen. Mara wischte das Glas, "
    "zündete die Lampe an und sah zu, wie der Lichtkegel über das dunkle Wasser glitt.",
]

EN_PARAGRAPHS = [
    "The keeper climbed the stairs of the lighthouse. The wind tore at her coat. "
    "Below, the waves were breaking against the black rocks of the bay.",
    "“Are you coming to the village tonight?” Jonas called up to her.",
    "She did not answer at once. The light had to burn before dark, and the old lens "
    "was fogged again.",
]


# Script files with a contradiction (Mara's age)
PLOT = "# Plot\nMara ist 30 Jahre alt und hütet den Leuchtturm von Skarvik."
NOTES = "# Figuren\nMara, 45, lebt seit ihrer Kindheit in Skarvik."


def long_text(paragraphs: list[str], repeat: int = 8) -> str:
    return "\n\n".join(paragraphs * repeat)


def make_epub(path: Path, paragraphs: list[str], title: str, author: str) -> Path:
    from ebooklib import epub

    book = epub.EpubBook()
    book.set_identifier("test-id")
    book.set_title(title)
    book.set_language("de")
    book.add_author(author)
    chapters = []
    for i in range(2):
        body = "".join(f"<p>{p}</p>" for p in paragraphs)
        chapter = epub.EpubHtml(title=f"Kapitel {i + 1}", file_name=f"c{i}.xhtml", lang="de")
        chapter.content = f"<h1>Kapitel {i + 1}</h1>{body}"
        book.add_item(chapter)
        chapters.append(chapter)
    book.toc = chapters
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = chapters
    epub.write_epub(str(path), book)
    return path


def make_pdf(path: Path, pages: list[list[str]], header: str) -> Path:
    """Each page: header, text lines (hyphenation possible), page number at the bottom."""
    import pymupdf

    doc = pymupdf.open()
    for number, lines in enumerate(pages, start=1):
        page = doc.new_page()
        page.insert_text((72, 40), header, fontsize=9)
        y = 90
        for line in lines:
            if line == "":
                y += 30  # paragraph spacing -> separate text block
                continue
            page.insert_text((72, y), line, fontsize=11)
            y += 16
        page.insert_text((300, 800), str(number), fontsize=9)
    doc.save(path)
    return path
