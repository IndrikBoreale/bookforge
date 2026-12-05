from app.bible import store as bible
from app.bible.models import EntityCreate
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.outline import store as outline
from app.outline.models import SetupInput, ThreadEvent, ThreadInput
from app.timeline import store as timeline
from app.timeline.models import StateCreate


def test_matrix_shows_who_appears_where_and_open_setups(client, book):
    jonas = bible.create_entity(book, EntityCreate(type="character", name="Jonas", aliases=["Jo"]))
    bible.create_entity(book, EntityCreate(type="character", name="Ilse", status="proposed"))
    bible.create_entity(book, EntityCreate(type="character", name="Nils"))
    bible.create_entity(book, EntityCreate(type="place", name="Skarvik"))
    for title, text in [
        (
            "Eins",
            "Mara steigt hinauf. Mara zündet das Licht an. Mara lacht. Jonas winkt. Ilse ruht.",
        ),
        ("Zwei", "Jo ruft vom Hafen. Jonathan antwortet nicht."),
    ]:
        number = chapters.create_chapter(book, ChapterCreate(title=title)).number
        chapters.add_version(book, number, text, "generated")
    chapters.create_chapter(book, ChapterCreate(title="Drei"))
    timeline.create_state(book, 3, StateCreate(entity_id=jonas.id, location="Hafen"))
    outline.create_thread(
        book,
        ThreadInput(
            title="Der Brief",
            events=[
                ThreadEvent(chapter=1, kind="opened"),
                ThreadEvent(chapter=2, kind="developed"),
            ],
            planned_resolve_chapter=3,
        ),
    )
    outline.create_thread(book, ThreadInput(title="Vorschlag", proposed=True))
    outline.create_setup(
        book, SetupInput(description="Schlüssel", planted_chapter=1, payoff_chapter=2)
    )
    outline.create_setup(book, SetupInput(description="Sturm", planted_chapter=1, payoff_chapter=3))

    data = client.get(f"/api/projects/{book}/story-matrix").json()

    assert [(c["number"], c["written"]) for c in data["chapters"]] == [
        (1, True),
        (2, True),
        (3, False),
    ]
    # Proposed characters, places and characters never named are left out;
    # "Jonathan" is not "Jonas", "Jo" is his alias
    rows = {r["name"]: (r["mentions"], r["states"]) for r in data["characters"]}
    assert rows == {
        "Mara Lindqvist": ({"1": 3}, []),
        "Jonas": ({"1": 1, "2": 1}, [3]),
    }
    assert [r["name"] for r in data["characters"]] == ["Mara Lindqvist", "Jonas"]
    (lane,) = data["threads"]
    assert [(e["chapter"], e["kind"]) for e in lane["events"]] == [(1, "opened"), (2, "developed")]
    assert lane["planned_resolve_chapter"] == 3
    assert [(s["description"], s["overdue"]) for s in data["setups"]] == [
        ("Schlüssel", True),
        ("Sturm", False),
    ]


def test_empty_book(client, project):
    data = client.get(f"/api/projects/{project['slug']}/story-matrix").json()
    assert data == {"chapters": [], "characters": [], "threads": [], "setups": []}


def _mentions(client, slug, text):
    bible.create_entity(slug, EntityCreate(type="character", name="Barto"))
    bible.create_entity(slug, EntityCreate(type="character", name="Max"))
    number = chapters.create_chapter(slug, ChapterCreate(title="")).number
    chapters.add_version(slug, number, text, "generated")
    data = client.get(f"/api/projects/{slug}/story-matrix").json()
    return {r["name"]: r["mentions"] for r in data["characters"]}


def test_german_genitive_counts_as_mention(client, project):
    # "Bartos" and "Max'" are genitives; "Bart" and "Maxim" are other words
    text = "Bartos Schwert lag neben Max' Hut. Bart und Maxim schliefen."
    assert _mentions(client, project["slug"], text) == {"Barto": {"1": 1}, "Max": {"1": 1}}


def test_genitive_only_in_german_books(client, project):
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"language": "en"})
    assert _mentions(client, slug, "Bartos sword and Max hat.") == {"Max": {"1": 1}}
