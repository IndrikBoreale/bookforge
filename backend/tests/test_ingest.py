import pytest

from app.errors import AppError
from app.ingest import extract
from tests.fixtures import DE_PARAGRAPHS, make_epub, make_pdf


def test_epub_in_spine_order_with_metadata(tmp_path):
    path = make_epub(tmp_path / "b.epub", DE_PARAGRAPHS, "Die Nebelküste", "Test Autorin")
    result = extract(path)
    assert result.title == "Die Nebelküste"
    assert result.author == "Test Autorin"
    assert result.text.startswith("Kapitel 1\n\nMara Lindqvist stieg")
    assert result.text.count("Kapitel 2") == 1
    assert "„Kommst du heute Abend noch ins Dorf?“" in result.text


def test_pdf_removes_running_headers_page_numbers_and_hyphenation(tmp_path):
    pages = [
        [
            "Mara stieg die Treppe zum Leucht-",
            "turm hinauf und sah aufs Meer.",
            "",
            "Der Wind war kalt. Nord-",
            "Süd-Achse blieb erhalten.",
        ],
        [
            "Jonas rief von unten herauf, doch sie antwortete nicht sofort.",
            "",
            "Das Licht musste brennen, bevor es dunkel wurde.",
        ],
        [
            "Am Hafen lagen die Netze in langen Reihen.",
            "",
            "Die Möwen schrien über dem Wasser, als die Boote heimkehrten.",
        ],
        [
            "Sie zündete die Lampe an und wartete auf die Nacht.",
            "",
            "Der Lichtkegel glitt über das dunkle Wasser.",
        ],
    ]
    result = extract(make_pdf(tmp_path / "b.pdf", pages, header="Die Nebelküste · Roman"))
    assert "Nebelküste · Roman" not in result.text
    assert "Leuchtturm hinauf" in result.text
    assert "Nord-Süd-Achse" in result.text
    assert not any(line.strip().isdigit() for line in result.text.split("\n"))
    assert "Mara stieg die Treppe zum Leuchtturm hinauf und sah aufs Meer." in result.text


def test_pdf_without_text_layer_is_rejected(tmp_path):
    import pymupdf

    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "leer.pdf")
    with pytest.raises(AppError) as exc:
        extract(tmp_path / "leer.pdf")
    assert exc.value.detail["code"] == "library.no_text"


def test_unsupported_type(tmp_path):
    (tmp_path / "x.docx").write_bytes(b"x")
    with pytest.raises(AppError) as exc:
        extract(tmp_path / "x.docx")
    assert exc.value.detail["code"] == "library.invalid_type"
