import io
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from docx import Document

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.export import book as export
from app.llm import client as llm
from app.projects.store import project_dir
from tests.helpers.book import CH1, CH2, make_book
from tests.helpers.llm import FakeLLM


@pytest.fixture
def book(client, project):
    slug = project["slug"]
    client.patch(
        f"/api/projects/{slug}",
        json={
            "book": {
                "author": "Ada Autorin",
                "subtitle": "Ein Roman",
                "copyright_year": 2027,
                "imprint": "Ada Autorin\nMusterstraße 1\n12345 Musterstadt",
                "acknowledgements": "Danke an alle.",
                "about_author": "Ada lebt am Meer.",
            }
        },
    )
    make_book(client, slug, [("Das Licht", CH1), ("", CH2)])
    return slug


def docx_from(response):
    assert response.status_code == 200, response.text
    return Document(io.BytesIO(response.content))


def test_docx_structure_for_kindle_create(client, book):
    response = client.post(f"/api/projects/{book}/book/export/docx")
    assert "attachment" in response.headers["content-disposition"]
    doc = docx_from(response)

    headings = [p for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert [h.text for h in headings] == [
        "Kapitel 1\nDas Licht",
        "Kapitel 2",
        "Danksagung",
        "Über den Autor",
    ]
    assert doc.styles["Heading 1"].paragraph_format.page_break_before is True

    texts = [p.text for p in doc.paragraphs]
    assert texts[0] == "Die Nebelküste"
    assert "Ein Roman" in texts and "Ada Autorin" in texts
    assert "© 2027 Ada Autorin" in texts
    assert "Musterstraße 1" in texts
    impressum = next(p for p in doc.paragraphs if p.text == "© 2027 Ada Autorin")
    assert impressum.paragraph_format.page_break_before is True

    # Typography and scene breaks
    assert "„Kommst du?“, rief Jonas – wie jeden Abend… Mara schwieg." in texts
    scene = next(p for p in doc.paragraphs if p.text == "* * *")
    assert scene.style.name == "Scene Break"
    after_heading = texts[texts.index("Kapitel 1\nDas Licht") + 1]
    first_para = next(p for p in doc.paragraphs if p.text == after_heading)
    assert first_para.style.name == "Body First"
    after_scene = doc.paragraphs[[p.text for p in doc.paragraphs].index("* * *") + 1]
    assert after_scene.style.name == "Body First"
    assert any(p.style.name == "Normal" and p.text.startswith("„Kommst") for p in doc.paragraphs)

    # Italic and bold as character formatting, no Markdown characters
    alt = next(p for p in doc.paragraphs if "alten Leuchtturm" in p.text)
    assert alt.text == "Mara stieg zum alten Leuchtturm hinauf."
    assert [r.text for r in alt.runs if r.italic] == ["alten"]
    niemand = next(p for p in doc.paragraphs if "Niemand" in p.text)
    assert [r.text for r in niemand.runs if r.bold] == ["Niemand"]
    assert not any("*" in t for t in texts if t != "* * *")

    # No headers/footers, no table of contents
    for section in doc.sections:
        assert all(not p.text for p in section.header.paragraphs)
        assert all(not p.text for p in section.footer.paragraphs)
    xml = zipfile.ZipFile(io.BytesIO(response.content)).read("word/document.xml").decode()
    assert "TOC" not in xml
    assert (
        'w:val="de-DE"'
        in zipfile.ZipFile(io.BytesIO(response.content)).read("word/styles.xml").decode()
    )


def test_english_book_labels_and_quotes(client, project):
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"language": "en", "book": {"author": "A. Author"}})
    make_book(client, slug, [("Light", '"Coming?" she asked - quietly.')])
    doc = docx_from(client.post(f"/api/projects/{slug}/book/export/docx"))
    texts = [p.text for p in doc.paragraphs]
    assert "Chapter 1\nLight" in texts
    assert "“Coming?” she asked—quietly." in texts


def test_preflight_errors_and_warnings(client, project):
    slug = project["slug"]
    pre = client.get(f"/api/projects/{slug}/book/preflight").json()
    assert pre["ok"] is False
    codes = {i["code"] for i in pre["items"]}
    assert {"export.no_chapters", "export.no_author", "export.no_imprint"} <= codes
    blocked = client.post(f"/api/projects/{slug}/book/export/docx")
    assert blocked.status_code == 400
    assert blocked.json()["detail"]["code"] == "export.blocked"

    client.patch(f"/api/projects/{slug}", json={"book": {"author": "Ada"}})
    make_book(client, slug, [("", CH1)])
    chapters.create_chapter(slug, ChapterCreate())
    client.post(
        f"/api/projects/{slug}/bible", json={"type": "place", "name": "X", "status": "proposed"}
    )
    pre = client.get(f"/api/projects/{slug}/book/preflight").json()
    assert pre["ok"] is True
    assert pre["chapters"] == 1
    warnings = {i["code"]: i["params"] for i in pre["items"]}
    assert warnings["export.skipped_chapters"] == {"numbers": "2"}
    assert warnings["export.open_proposals"] == {"count": 1}
    assert warnings["export.untitled_chapters"] == {"numbers": "1"}


def test_markdown_and_epub_export(client, book):
    md = client.post(f"/api/projects/{book}/book/export/md")
    assert md.status_code == 200
    text = md.content.decode()
    assert text.startswith("# Die Nebelküste")
    assert "# Kapitel 1: Das Licht" in text and "# Kapitel 2\n" in text
    assert "„Kommst du?“" in text

    epub = client.post(f"/api/projects/{book}/book/export/epub")
    assert epub.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(epub.content))
    names = archive.namelist()
    assert "mimetype" in names
    content = " ".join(
        archive.read(n).decode("utf-8", "ignore") for n in names if n.endswith("xhtml")
    )
    assert "Kapitel 1: Das Licht" in content and "Danksagung" in content
    opf = next(archive.read(n).decode() for n in names if n.endswith(".opf"))
    assert "Ada Autorin" in opf and "de-DE" in opf


FINDING = {
    "category": "contradiction",
    "severity": "high",
    "chapters": [1, 2],
    "quote": "Der Wind war kalt und nass.",
    "explanation": "Wetter widerspricht sich.",
    "suggestion": "Angleichen.",
}


def test_review_with_continuity(client, book):
    # A bad finding is dropped, the others are kept
    bad = {**FINDING, "category": "weather", "quote": "Falsche Kategorie."}
    fake = FakeLLM({"findings": {"findings": [bad, FINDING]}}, strict=True).install()
    report = client.post(f"/api/projects/{book}/book/review", json={"continuity": True}).json()
    assert report["continuity_error"] is None
    assert [f["quote"] for f in report["continuity"]] == [FINDING["quote"]]
    assert report["continuity"][0]["category"] == "contradiction"
    (call,) = fake.calls
    prompt = call["prompt"]
    assert "# Kapitel 1: Das Licht" in prompt and "Jonas wartete am Hafen" in prompt
    assert call["effort"] == "high" and call["schema"]
    assert report["chapters"] == [1, 2]
    assert [c["number"] for c in report["checks"]] == [1, 2]
    assert report["languagetool"] == "unavailable"
    assert any(r["phrase"] == "der wind war kalt und nass" for r in report["repetitions"])
    assert len(report["repetitions"]) == 1
    assert len(report["drift"]) == 2
    assert "too_short" in report["drift"][0]["flags"]

    latest = client.get(f"/api/projects/{book}/book/review").json()
    assert latest["created_at"] == report["created_at"]
    pre = client.get(f"/api/projects/{book}/book/preflight").json()
    assert any(i["code"] == "export.review_findings" for i in pre["items"])


def test_review_without_claude_still_runs(client, book):
    report = client.post(f"/api/projects/{book}/book/review", json={"continuity": True}).json()
    assert report["continuity"] is None
    assert report["continuity_error"]["code"] == "llm.no_api_key"
    assert report["drift"]

    skip = client.post(f"/api/projects/{book}/book/review", json={"continuity": False}).json()
    assert skip["continuity"] is None and skip["continuity_error"] is None


def test_review_needs_text(client, project):
    response = client.post(f"/api/projects/{project['slug']}/book/review", json={})
    assert response.json()["detail"]["code"] == "book.no_text"
    assert client.get(f"/api/projects/{project['slug']}/book/review").json() is None


def test_typography_units():
    from app.export.typography import normalize

    assert normalize("Er sagte 'nein'. Paul's Hut, geht's?", "de") == (
        "Er sagte ‚nein‘. Paul’s Hut, geht’s?"
    )
    assert normalize("“Hallo”, rief sie.", "de") == "„Hallo“, rief sie."
    assert normalize("It's 'fine' - really...", "en") == "It’s ‘fine’—really…"


def test_repeated_passage_is_reported_once(client, project):
    from app.book.review import repetitions

    passage = (
        "Sie dachte an das Meer, an den Hafen, an die Boote, an die Netze, an die Fischer "
        "und an all die Jahre, die sie hier allein verbracht hatte."
    )
    book = [
        (1, "", f"Anfang eins. {passage} Ende eins."),
        (2, "", f"Anfang zwei. {passage} Ende zwei. Der graue Nebel kam. Der graue Nebel kam."),
        (3, "", "Der graue Nebel kam wieder."),
    ]
    result = repetitions(project["slug"], book)
    phrases = [r.phrase for r in result]
    passage_hits = [r for r in result if r.continues]
    assert len(passage_hits) == 1
    assert passage_hits[0].phrase.startswith("sie dachte an das meer")
    assert not any("netze" in p or "fischer" in p for p in phrases)
    nebel = next(r for r in result if r.phrase == "der graue nebel kam")
    assert nebel.total == 3 and nebel.chapters == [2, 3]


def test_an_unexpected_error_in_the_continuity_check_is_logged(client, book, caplog):
    """The rest of the review still runs."""

    def broken(**kwargs):
        raise RuntimeError("boom")

    llm.set_llm(broken)
    report = client.post(f"/api/projects/{book}/book/review", json={"continuity": True}).json()
    assert report["continuity"] is None and report["continuity_error"] == {"code": "unknown"}
    assert len(report["checks"]) == 2 and report["drift"]
    [record] = [r for r in caplog.records if r.name == "app.book.review"]
    assert "boom" in str(record.exc_info[1]) and book in record.getMessage()


def test_an_expected_error_in_the_continuity_check_is_not_logged(client, book, caplog):
    client.post(f"/api/projects/{book}/book/review", json={"continuity": True})
    assert [r for r in caplog.records if r.name == "app.book.review"] == []


def test_exports_within_a_minute_get_files_of_their_own(client, book, monkeypatch):
    """The second one must not write over the file that is still being sent for the first."""

    class Now(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 1, 2, 3, 4, tzinfo=tz)

    monkeypatch.setattr(export, "datetime", Now)
    url = f"/api/projects/{book}/book/export/md"
    assert client.post(url).status_code == client.post(url).status_code == 200
    files = sorted(f.name for f in (project_dir(book) / "export").iterdir())
    assert len(files) == 2
    assert all("20260102-0304" in name and name.endswith(".md") for name in files)
    # Also before the first one is written: both may be built at the same time
    with ThreadPoolExecutor(8) as pool:
        paths = list(pool.map(lambda _: export.export_path(book, "ssml.zip"), range(40)))
    assert len(set(paths)) == 40
    assert all(path.name.endswith(".ssml.zip") for path in paths)
