"""Editor round trip: Word file with tracked changes and comments back into the chapters."""

import pytest

from app.chapters import issues
from app.chapters import store as chapters
from app.export import book as export
from tests.helpers.book import CH1, CH2, make_book
from tests.helpers.docx_edits import DocxEditor
from tests.helpers.llm import FakeLLM


@pytest.fixture
def exported(client, project):
    """The book's own Word export, as it goes to the editor."""
    slug = project["slug"]
    make_book(client, slug, [("Leuchtturm", CH1), ("Nebel", CH2)])
    path = export.build_docx(export.collect(slug), export.export_path(slug, "docx"))
    return slug, path.read_bytes()


def _upload(client, slug, data, name="lektorat.docx"):
    return client.post(
        f"/api/projects/{slug}/editor-import",
        files={"file": (name, data, "application/octet-stream")},
    )


def _edited(data: bytes) -> bytes:
    doc = DocxEditor(data)
    doc.replace("Mara stieg", "Leuchtturm", "Turm")
    doc.insert_after("Sie zündete", "Das Licht flackerte.")
    doc.delete("Jonas wartete")
    doc.comment("Am Morgen lag Nebel", "Welcher Nebel? Bitte genauer.")
    return doc.save()


def test_changes_are_placed_per_paragraph(client, exported):
    slug, data = exported
    fake = FakeLLM(strict=True).install()
    result = _upload(client, slug, _edited(data)).json()
    assert result["tracked"] is True
    assert result["comments"] == 1
    ch1, ch2 = result["chapters"]
    assert ch1["status"] == "pending" and ch2["status"] == "pending"
    # Emphasis of the changed paragraph is kept as Markdown
    assert [(c["start"], c["end"], c["new"]) for c in ch1["changes"]] == [
        (0, 1, ["Mara stieg zum *alten* Turm hinauf."]),
        (4, 4, ["Das Licht flackerte."]),
    ]
    assert ch1["changes"][0]["old"] == ["Mara stieg zum *alten* Leuchtturm hinauf."]
    assert [(c["start"], c["end"], c["new"]) for c in ch2["changes"]] == [(1, 2, [])]
    assert fake.calls == []


def test_comments_become_open_issues(client, exported):
    slug, data = exported
    _upload(client, slug, _edited(data))
    found = issues.list_issues(slug, status="open", chapter=2)
    assert [(i.source, i.category) for i in found] == [("editor", "editor_comment")]
    assert found[0].explanation == "Lektorin: Welcher Nebel? Bitte genauer."
    assert found[0].quote.startswith("Am Morgen lag Nebel über Skarvik.")
    # Importing the same file again does not add the comment twice
    _upload(client, slug, _edited(data))
    assert len(issues.list_issues(slug, status="open", chapter=2)) == 1


def test_accept_some_changes_unlocks_the_chapter(client, exported):
    slug, data = exported
    _upload(client, slug, _edited(data))
    before = chapters.current_content(slug, 1)
    response = client.post(f"/api/projects/{slug}/editor-import/chapters/1", json={"accept": [2]})
    assert response.status_code == 200, response.text
    assert response.json()["chapters"][0]["status"] == "applied"
    text = chapters.current_content(slug, 1)
    # Change 1 rejected: the first paragraph keeps its exact original form
    assert text.startswith("Mara stieg zum *alten* Leuchtturm hinauf.")
    assert text.endswith(
        "Sie zündete die Lampe an. Der Wind war kalt und nass.\n\nDas Licht flackerte."
    )
    assert text.split("\n\n")[:3] == before.split("\n\n")[:3]
    assert chapters.list_versions(slug, 1)[0].kind == "editor"
    assert chapters.get_chapter(slug, 1).status == "review_pending"
    again = client.post(f"/api/projects/{slug}/editor-import/chapters/1", json={"accept": [2]})
    assert again.json()["detail"]["code"] == "editor.no_changes"


def test_reject_all_keeps_the_chapter(client, exported):
    slug, data = exported
    _upload(client, slug, _edited(data))
    versions = len(chapters.list_versions(slug, 2))
    result = client.post(f"/api/projects/{slug}/editor-import/chapters/2", json={"accept": []})
    assert result.json()["chapters"][1]["status"] == "discarded"
    assert len(chapters.list_versions(slug, 2)) == versions
    assert chapters.get_chapter(slug, 2).status == "approved"


def test_chapter_changed_since_export_is_stale(client, exported):
    slug, data = exported
    chapters.unlock_for_fix(slug, 2)
    chapters.add_version(slug, 2, CH2 + "\n\nNeuer Absatz.", "edited")
    result = _upload(client, slug, _edited(data)).json()
    assert [c["status"] for c in result["chapters"]] == ["pending", "stale"]
    assert result["chapters"][1]["changes"] == []
    # Comments of a stale chapter are still imported
    assert result["chapters"][1]["comments"] == 1


def test_chapter_changed_between_import_and_apply(client, exported):
    slug, data = exported
    _upload(client, slug, _edited(data))
    chapters.unlock_for_fix(slug, 1)
    chapters.add_version(slug, 1, CH1 + "\n\nNachtrag.", "edited")
    response = client.post(f"/api/projects/{slug}/editor-import/chapters/1", json={"accept": [1]})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "editor.chapter_changed"
    assert (
        client.get(f"/api/projects/{slug}/editor-import").json()["chapters"][0]["status"] == "stale"
    )


def test_file_without_tracked_changes_and_broken_files(client, exported):
    slug, data = exported
    plain = _upload(client, slug, data).json()
    assert plain["tracked"] is False and plain["chapters"] == []
    broken = _upload(client, slug, b"not a zip")
    assert broken.json()["detail"]["code"] == "editor.not_docx"
