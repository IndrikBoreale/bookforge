import json

import pytest

from app.appendix import service as appendix
from app.chapters import store as chapters
from app.projects.db import connect
from tests.helpers.book import make_book

TEXTS = [
    ("Leuchtturm", "Mara stieg hinauf. Maras Lampe brannte.\n\nMaraton ist kein Name."),
    ("Hafen", "Jonas wartete. „Mara?“, rief er. mara schwieg."),
]


def _url(project, path):
    return f"/api/projects/{project['slug']}{path}"


def test_search_finds_whole_words_with_context(client, project):
    make_book(client, project["slug"], TEXTS, approve=False)
    result = client.post(_url(project, "/search"), json={"query": "Mara"}).json()
    # Whole word, case-insensitive: "Maras" and "Maraton" do not count
    assert result["total"] == 3
    assert result["chapters"] == 2
    assert [h["chapter"] for h in result["hits"]] == [1, 2, 2]
    assert result["hits"][0]["after"].startswith(" stieg")
    assert not result["truncated"]

    exact = client.post(
        _url(project, "/search"), json={"query": "mara", "case_sensitive": True}
    ).json()
    assert exact["total"] == 1

    partial = client.post(_url(project, "/search"), json={"query": "Mara", "whole_word": False})
    assert partial.json()["total"] == 5


def test_search_text_is_never_a_regex(client, project):
    make_book(client, project["slug"], [("Eins", "Ein Satz (mit Klammer).*")], approve=False)
    result = client.post(_url(project, "/search"), json={"query": "(a+)+$", "whole_word": False})
    assert result.status_code == 200
    assert result.json()["total"] == 0
    dot = client.post(_url(project, "/search"), json={"query": ".*", "whole_word": False})
    assert dot.json()["total"] == 1


def test_replace_unlocks_approved_chapters(client, project):
    slug = project["slug"]
    make_book(client, slug, TEXTS, approve=True)
    result = client.post(
        _url(project, "/search/replace"),
        json={"query": "Jonas", "replacement": r"Jo\1nas", "case_sensitive": True},
    ).json()
    assert result == {"replaced": 1, "chapters": [2], "unlocked": [2]}
    assert chapters.current_content(slug, 2).startswith(r"Jo\1nas wartete.")
    chapter = chapters.get_chapter(slug, 2)
    assert chapter.status == "review_pending"
    assert chapters.list_versions(slug, 2)[0].kind == "replace"
    # Untouched chapters keep their approval
    assert chapters.get_chapter(slug, 1).status == "approved"


def test_replace_only_selected_chapters(client, project):
    slug = project["slug"]
    make_book(client, slug, TEXTS, approve=False)
    result = client.post(
        _url(project, "/search/replace"),
        json={"query": "Mara", "replacement": "Lena", "chapters": [2]},
    ).json()
    assert result["chapters"] == [2]
    assert result["unlocked"] == []
    assert "Mara stieg" in chapters.current_content(slug, 1)
    assert chapters.current_content(slug, 2) == "Jonas wartete. „Lena?“, rief er. Lena schwieg."


def test_rename_entity_everywhere(client, project):
    slug = project["slug"]
    make_book(client, slug, TEXTS, approve=True)
    mara = client.post(
        _url(project, "/bible"),
        json={"type": "character", "name": "Mara", "description": "Maras Bruder ist Jonas."},
    ).json()
    with connect(slug) as conn:
        conn.execute(
            "INSERT INTO chapter_timeline (chapter, events, updated_at) VALUES (1, ?, '')",
            (json.dumps(["Mara zündet die Lampe an"]),),
        )
    result = client.post(
        _url(project, f"/bible/{mara['id']}/rename"), json={"new_name": "Lena", "keep_alias": True}
    ).json()
    assert result["entity"]["name"] == "Lena"
    assert result["entity"]["aliases"] == ["Mara"]
    assert result["entity"]["description"] == "Lenas Bruder ist Jonas."
    assert result["chapters"] == [1, 2]
    assert result["unlocked"] == [1, 2]
    # Genitive kept, other words and lower case untouched
    assert chapters.current_content(slug, 1).startswith("Lena stieg hinauf. Lenas Lampe")
    assert "Maraton" in chapters.current_content(slug, 1)
    assert "mara schwieg" in chapters.current_content(slug, 2)
    # Summaries ("Zusammenfassung 1") have no name; description and timeline count
    assert result["book_fields"] == 2
    with connect(slug) as conn:
        events = conn.execute("SELECT events FROM chapter_timeline").fetchone()[0]
    assert json.loads(events) == ["Lena zündet die Lampe an"]


def test_rename_checks_conflicts_before_changing_text(client, project):
    slug = project["slug"]
    make_book(client, slug, TEXTS, approve=False)
    mara = client.post(_url(project, "/bible"), json={"type": "character", "name": "Mara"}).json()
    client.post(_url(project, "/bible"), json={"type": "character", "name": "Jonas"})
    clash = client.post(_url(project, f"/bible/{mara['id']}/rename"), json={"new_name": "jonas"})
    assert clash.status_code == 409
    assert clash.json()["detail"]["code"] == "bible.name_conflict"
    assert "Mara stieg" in chapters.current_content(slug, 1)

    same = client.post(_url(project, f"/bible/{mara['id']}/rename"), json={"new_name": " Mara "})
    assert same.json()["detail"]["code"] == "search.same_name"


def test_rename_changes_the_texts_stored_outside_the_book_tables(client, project):
    slug = project["slug"]
    make_book(client, slug, TEXTS, approve=True)
    url = _url(project, "")
    mara = client.post(f"{url}/bible", json={"type": "character", "name": "Mara"}).json()
    client.patch(
        url, json={"description": "Mara jagt.", "book": {"acknowledgements": "Danke, Mara!"}}
    )
    client.put(f"{url}/content-notes", json={"text": "Maras Trauer"})
    client.put(
        f"{url}/marketing",
        json={
            "blurb": "<p>Mara muss.</p>",
            "keywords": ["Mara Saga"],
            "author_bio": "Mara Muster schreibt.",
        },
    )
    line = {"entity_id": mara["id"], "text": "Mara hütet das Licht."}
    client.put(f"{url}/appendix", json={"entries": [line]})
    client.put(
        f"{url}/script-timeline", json={"events": [{"time_anchor": "Maras Tag", "event": "Mara"}]}
    )

    result = client.post(f"{url}/bible/{mara['id']}/rename", json={"new_name": "Lena"}).json()
    assert result["book_fields"] == 7
    changed = client.get(url).json()
    assert changed["description"] == "Lena jagt."
    assert client.get(f"{url}/content-notes").json()["text"] == "Lenas Trauer"
    texts = client.get(f"{url}/marketing").json()["texts"]
    assert (texts["blurb"], texts["keywords"]) == ("<p>Lena muss.</p>", ["Lena Saga"])
    # Renamed chapters lost their approval, so the appendix lists nothing until they are approved
    assert appendix.store.load(slug).texts == {mara["id"]: "Lena hütet das Licht."}
    # Real people stay
    assert changed["book"]["acknowledgements"] == "Danke, Mara!"
    assert texts["author_bio"] == "Mara Muster schreibt."


def test_hit_context_is_cut_at_whole_words(client, project):
    slug = project["slug"]
    text = "Wortanfang " * 10 + "Mara " + "Wortende " * 10
    make_book(client, slug, [("Eins", text)], approve=False)
    hit = client.post(_url(project, "/search"), json={"query": "Mara"}).json()["hits"][0]
    assert hit["before"].startswith("… Wortanfang ")
    assert hit["after"].endswith(" Wortende …")
    assert set(hit["before"].split()) == {"…", "Wortanfang"}


@pytest.mark.parametrize(
    ("old", "new", "text", "expected"),
    [
        # Issue #319: the genitive follows the new name
        ("Hans", "Peter", "Hans' Boot. Hans kam.", "Peters Boot. Peter kam."),
        ("Peter", "Klaus", "Peters Boot. Peter’s Hut.", "Klaus' Boot. Klaus’s Hut."),
        ("Peter", "Max", "Peters Boot.", "Max' Boot."),
        ("Mara", "Lena", "Maras Lampe, Mara's Lampe.", "Lenas Lampe, Lena's Lampe."),
        ("Fritz", "Hans", "Fritz’ Hund.", "Hans’ Hund."),
    ],
)
def test_rename_adapts_the_german_genitive(client, project, old, new, text, expected):
    slug = project["slug"]
    make_book(client, slug, [("Eins", text)], approve=False)
    entity = client.post(_url(project, "/bible"), json={"type": "character", "name": old}).json()
    client.post(_url(project, f"/bible/{entity['id']}/rename"), json={"new_name": new})
    assert chapters.current_content(slug, 1) == expected
