"""Paperback PDF for KDP Print (export/print_pdf.py), typeset locally with Typst."""

import pymupdf
import pytest

from app.export import print_pdf
from tests.helpers.book import make_book
from tests.helpers.llm import FakeLLM

TEXTS = [
    (
        "Leuchtturm",
        "Mara stieg zum **alten** Leuchtturm hinauf.\n\n"
        "Sie las #let x = 1 und $a^2$ und = Überschrift laut vor.\n\n* * *\n\n"
        '"Kommst du?", rief Jonas.',
    ),
    ("Hafen", "Am Morgen lag Nebel über Skarvik. " * 40),
]


def _export(client, slug):
    return client.post(f"/api/projects/{slug}/book/export/pdf")


def _ready(client, project, **print_settings):
    slug = project["slug"]
    make_book(client, slug, TEXTS)
    book = {"author": "Ada Autorin", "imprint": "Verlag Nord\nHafenweg 1"}
    if print_settings:
        book["print"] = print_settings
    assert client.patch(f"/api/projects/{slug}", json={"book": book}).status_code == 200
    return slug


def test_pdf_has_the_trim_size_and_the_text_as_plain_text(client, project):
    slug = _ready(client, project, trim="6x9", paper="white")
    fake = FakeLLM(strict=True).install()
    response = _export(client, slug)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    with pymupdf.open(stream=response.content, filetype="pdf") as doc:
        assert (round(doc[0].rect.width), round(doc[0].rect.height)) == (432, 648)
        text = "".join(page.get_text() for page in doc).replace("\n", " ")
        fonts = {f[3] for page in doc for f in page.get_fonts()}
    # Typst syntax in the book is printed, never evaluated
    assert "#let x = 1" in text and "$a^2$" in text and "= Überschrift" in text
    assert "Kapitel 1" in text and "Verlag Nord" in text and "* * *" in text
    assert "**" not in text
    assert any("Bold" in f for f in fonts)
    assert fake.calls == []


def test_print_info_with_pages_spine_and_warnings(client, project):
    slug = _ready(client, project, trim="5x8", paper="cream")
    assert client.get(f"/api/projects/{slug}/book/print").json() is None
    _export(client, slug)
    info = client.get(f"/api/projects/{slug}/book/print").json()
    assert info["trim"] == "5x8" and info["paper"] == "cream"
    assert 4 <= info["pages"] < 24
    assert info["spine_in"] == round(info["pages"] * 0.0025, 3)
    assert info["inside_in"] == pytest.approx(0.375 + print_pdf.INSIDE_EXTRA)
    assert info["warnings"] == ["too_few_pages", "no_spine_text"]
    assert info["file"].endswith(".pdf")


def test_export_is_blocked_like_the_other_formats(client, project):
    make_book(client, project["slug"], TEXTS, approve=False)
    response = _export(client, project["slug"])
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "export.blocked"


@pytest.mark.parametrize(
    ("pages", "margin"), [(24, 0.375), (150, 0.375), (151, 0.5), (500, 0.625), (828, 0.875)]
)
def test_inside_margin_follows_kdp_bands(pages, margin):
    assert print_pdf.inside_margin(pages) == pytest.approx(margin + print_pdf.INSIDE_EXTRA)


def test_kdp_constants_match_the_checked_help_pages():
    # Sources: docs/kdp-print.md (checked 2026-12-10)
    assert print_pdf.INSIDE_MIN == (
        (150, 0.375),
        (300, 0.5),
        (500, 0.625),
        (700, 0.75),
        (828, 0.875),
    )
    assert min(print_pdf.OUTSIDE, print_pdf.TOP, print_pdf.BOTTOM) >= 0.25
    assert print_pdf.MIN_PAGES == 24
    assert print_pdf.MAX_PAGES == {"white": 828, "cream": 776}
    assert print_pdf.SPINE_TEXT_PAGES == 80
    assert print_pdf.PAPER == {"white": 0.002252, "cream": 0.0025}
    assert print_pdf.TRIMS == {
        "5x8": (5.0, 8.0),
        "5.06x7.81": (5.06, 7.81),
        "5.25x8": (5.25, 8.0),
        "5.5x8.5": (5.5, 8.5),
        "6x9": (6.0, 9.0),
    }


@pytest.mark.parametrize(
    ("pages", "paper", "spine_in"), [(200, "white", 0.4504), (300, "cream", 0.75)]
)
def test_spine_width_is_pages_times_kdp_paper_thickness(pages, paper, spine_in):
    assert pages * print_pdf.PAPER[paper] == pytest.approx(spine_in)


def test_trim_5_06x7_81_sets_the_page_size(client, project):
    slug = _ready(client, project, trim="5.06x7.81")
    with pymupdf.open(stream=_export(client, slug).content, filetype="pdf") as doc:
        size = (doc[0].rect.width, doc[0].rect.height)
    assert size == pytest.approx((5.06 * 72, 7.81 * 72), abs=0.5)


def test_print_settings_are_validated(client, project):
    slug = project["slug"]
    bad = client.patch(f"/api/projects/{slug}", json={"book": {"print": {"trim": "4x6"}}})
    assert bad.status_code == 422
    ok = client.patch(f"/api/projects/{slug}", json={"book": {"print": {"font_size": 12}}})
    assert ok.json()["book"]["print"] == {"trim": "5.5x8.5", "font_size": 12, "paper": "cream"}


def test_chapters_start_on_right_pages_and_empty_pages_stay_empty(client, project):
    slug = _ready(client, project)
    with pymupdf.open(stream=_export(client, slug).content, filetype="pdf") as doc:
        texts = [page.get_text() for page in doc]
    starts = [i + 1 for i, text in enumerate(texts) if text.startswith("Kapitel")]
    # Right-hand pages have odd numbers in the PDF
    assert starts and all(n % 2 == 1 for n in starts)
    # The page before chapter 2 has no text, no running head and no page number
    assert texts[starts[1] - 2].strip() == ""
