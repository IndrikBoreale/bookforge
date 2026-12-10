from app.activity import service as activity
from app.bible import store as bible
from app.bible.models import EntityCreate
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.outline import store as outline
from app.outline.models import SetupInput, ThreadInput
from app.timeline import store as timeline
from app.timeline.models import StateCreate

ENDING = " ".join(f"wort{i}" for i in range(100)) + " Das Licht erlosch."


def test_briefing_gathers_what_the_chapter_needs(client, book):
    mara = next(e for e in bible.list_entities(book) if e.name == "Mara Lindqvist")
    jonas = bible.create_entity(book, EntityCreate(type="character", name="Jonas Brekke"))
    chapters.create_chapter(book, ChapterCreate(title="Die Nacht"))
    chapters.add_version(book, 1, ENDING, "generated")
    chapters.mark_approved(book, 1, "Mara entzündet das Licht.")
    chapters.create_chapter(book, ChapterCreate(title="Der Morgen", brief="Mara wartet am Hafen."))
    timeline.create_state(book, 1, StateCreate(entity_id=mara.id, location="Leuchtturm"))
    timeline.create_state(book, 1, StateCreate(entity_id=jonas.id, location="Hafen"))
    outline.create_thread(book, ThreadInput(title="Der Brief", planned_resolve_chapter=2))
    outline.create_thread(book, ThreadInput(title="Der Sturm", planned_resolve_chapter=1))
    outline.create_thread(book, ThreadInput(title="Später", planned_resolve_chapter=5))
    outline.create_thread(
        book, ThreadInput(title="Erledigt", planned_resolve_chapter=2, status="resolved")
    )
    outline.create_setup(book, SetupInput(description="Der Schlüssel", payoff_chapter=2))
    outline.create_setup(book, SetupInput(description="Vorschlag", payoff_chapter=2, proposed=True))
    activity.record(book, "chapter_drafted", 2, version=1)
    activity.record(book, "chapter_approved", 1)

    data = client.get(f"/api/projects/{book}/chapters/2/briefing").json()

    previous = data["previous"]
    assert (previous["number"], previous["summary"]) == (1, "Mara entzündet das Licht.")
    assert previous["ending"].startswith("… ") and previous["ending"].endswith("Das Licht erlosch.")
    assert len(previous["ending"].split()) == 61
    assert [(t["title"], t["due"]) for t in data["threads"]] == [
        ("Der Brief", "due"),
        ("Der Sturm", "overdue"),
    ]
    assert [s["description"] for s in data["setups"]] == ["Der Schlüssel"]
    # Only the characters the chapter plan names (by name or alias)
    assert [(c["name"], c["location"]) for c in data["characters"]] == [
        ("Mara Lindqvist", "Leuchtturm")
    ]
    assert [e["kind"] for e in data["activity"]] == ["chapter_drafted"]


def test_first_chapter_without_plan_shows_all_characters(client, book):
    mara = next(e for e in bible.list_entities(book) if e.name == "Mara Lindqvist")
    chapters.create_chapter(book, ChapterCreate(title="Anfang"))
    timeline.create_state(book, 1, StateCreate(entity_id=mara.id, condition="müde"))

    data = client.get(f"/api/projects/{book}/chapters/1/briefing").json()
    assert data["previous"] is None
    assert data["threads"] == [] and data["setups"] == []
    # States of chapter 1 describe its end, so they are not yet the start of chapter 1
    assert data["characters"] == []


def test_unknown_chapter(client, project):
    response = client.get(f"/api/projects/{project['slug']}/chapters/9/briefing")
    assert response.status_code == 404
