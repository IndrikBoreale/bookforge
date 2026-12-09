from app.appendix.models import GeneratedAppendix
from app.export import book as export
from tests.helpers import series as series_helpers
from tests.helpers.book import make_book
from tests.helpers.llm import FakeLLM

series = series_helpers.series

TEXTS = [
    ("Leuchtturm", "Mara stieg zum Leuchtturm hinauf.\n\nJonas rief vom Hafen in Skarvik."),
    ("Hafen", "Am Morgen lag Nebel über Skarvik."),
]


def _url(project, path=""):
    return f"/api/projects/{project['slug']}/appendix{path}"


def _entity(client, project, **data):
    response = client.post(f"/api/projects/{project['slug']}/bible", json=data)
    assert response.status_code == 201
    return response.json()


def _setup(client, project):
    make_book(client, project["slug"], TEXTS)
    mara = _entity(client, project, type="character", name="Mara", description="Wird verraten.")
    jonas = _entity(client, project, type="character", name="Jonas Brekke", aliases=["Jonas"])
    skarvik = _entity(client, project, type="place", name="Skarvik", description="Hafendorf.")
    _entity(client, project, type="character", name="Tove", description="Kommt nie vor.")
    _entity(client, project, type="term", name="Nebelzoll", status="proposed")
    return mara, jonas, skarvik


def test_entries_are_confirmed_names_from_approved_chapters(client, project):
    _setup(client, project)
    appendix = client.get(_url(project)).json()
    assert [(e["name"], e["section"]) for e in appendix["entries"]] == [
        ("Jonas Brekke", "characters"),
        ("Mara", "characters"),
        ("Skarvik", "places"),
    ]
    assert appendix["entries"][1]["text"] == "Wird verraten."
    assert not appendix["entries"][1]["own_text"]
    assert appendix["settings"] == {
        "characters": False,
        "places": False,
        "glossary": False,
        "previously": False,
    }
    assert not appendix["is_sequel"]


def test_appendices_are_off_by_default_in_the_export(client, project):
    _setup(client, project)
    text = export.build_markdown(export.collect(project["slug"]))
    assert "Personenverzeichnis" not in text


def test_own_texts_exclusions_and_export(client, project):
    mara, jonas, skarvik = _setup(client, project)
    updated = client.put(
        _url(project),
        json={
            "settings": {"characters": True, "places": True, "glossary": True},
            "entries": [
                {"entity_id": mara["id"], "text": "Wärterin des Leuchtturms."},
                {"entity_id": skarvik["id"], "include": False},
            ],
        },
    ).json()
    by_name = {e["name"]: e for e in updated["entries"]}
    assert by_name["Mara"]["own_text"]
    assert not by_name["Skarvik"]["include"]

    text = export.build_markdown(export.collect(project["slug"]))
    assert (
        "# Personenverzeichnis\n\n**Jonas Brekke**\n\n**Mara** – Wärterin des Leuchtturms." in text
    )
    # Excluded entry, empty section and the glossary without entries are left out
    assert "# Orte" not in text
    assert "# Glossar" not in text
    assert text.index("Personenverzeichnis") > text.index("Am Morgen")

    path = export.build_docx(
        export.collect(project["slug"]), export.export_path(project["slug"], "docx")
    )
    from docx import Document

    paragraphs = [p.text for p in Document(str(path)).paragraphs]
    assert "Personenverzeichnis" in paragraphs
    assert "Mara – Wärterin des Leuchtturms." in paragraphs

    reset = client.put(_url(project), json={"entries": [{"entity_id": mara["id"], "text": None}]})
    assert {e["name"]: e["text"] for e in reset.json()["entries"]}["Mara"] == "Wird verraten."


def test_generate_writes_spoiler_free_texts(client, project):
    mara, jonas, skarvik = _setup(client, project)
    client.put(_url(project), json={"entries": [{"entity_id": skarvik["id"], "include": False}]})
    fake = FakeLLM(
        {
            GeneratedAppendix: {
                "entries": [
                    {"entity_id": mara["id"], "text": "Hütet den Leuchtturm."},
                    {"entity_id": skarvik["id"], "text": "Nicht angefragt."},
                    {"entity_id": 999, "text": "Unbekannt."},
                ],
                "previously": "Soll ignoriert werden.",
            }
        },
        strict=True,
    ).install()
    result = client.post(_url(project, "/generate")).json()
    assert len(fake.calls) == 1
    prompt = fake.calls[0]["prompt"]
    assert f"[{mara['id']}] Mara (character): Wird verraten." in prompt
    assert "Skarvik" not in prompt
    by_name = {e["name"]: e["text"] for e in result["entries"]}
    assert by_name["Mara"] == "Hütet den Leuchtturm."
    assert by_name["Skarvik"] == "Hafendorf."
    # Not a sequel: no "Previously" text
    assert result["previously"] == ""


def test_nothing_calls_claude_without_generate(client, project):
    _setup(client, project)
    fake = FakeLLM(strict=True).install()
    client.put(_url(project), json={"settings": {"characters": True}})
    client.get(_url(project))
    export.build_markdown(export.collect(project["slug"]))
    assert fake.calls == []


def test_previously_for_a_sequel(client, project, series):
    slug = series["slug"]
    client.put(
        f"/api/series/{slug}/volumes/{project['slug']}/summary",
        json={"summary": "Mara entzündet das Leuchtfeuer wieder."},
    )
    volume = client.post(f"/api/series/{slug}/volumes/next", json={"title": "Band zwei"}).json()
    client.post(f"/api/series/{slug}/bible", json={"type": "character", "name": "Ole Strand"})
    make_book(
        client, volume["slug"], [("Rückkehr", "Mara kehrt zurück. Ole wartet. Ole Strand nickt.")]
    )
    url = f"/api/projects/{volume['slug']}/appendix"

    appendix = client.get(url).json()
    assert appendix["is_sequel"]
    assert appendix["previously_default"] == (
        "**Band 1: Die Nebelküste**\n\nMara entzündet das Leuchtfeuer wieder."
    )
    # Series Bible entries count too (negative IDs)
    assert [(e["name"], e["entity_id"] < 0) for e in appendix["entries"]] == [("Ole Strand", True)]

    client.put(url, json={"settings": {"previously": True, "characters": True}})
    text = export.build_markdown(export.collect(volume["slug"]))
    assert "# Was bisher geschah\n\n**Band 1: Die Nebelküste**" in text
    assert text.index("Was bisher geschah") < text.index("Rückkehr")
    assert "**Ole Strand**" in text


def test_concurrent_saves_keep_every_change(client, project):
    from concurrent.futures import ThreadPoolExecutor

    from app.appendix import service
    from app.appendix.models import AppendixUpdate, EntryUpdate

    _setup(client, project)
    slug = project["slug"]

    def save(i: int) -> None:
        service.update_appendix(
            slug, AppendixUpdate(entries=[EntryUpdate(entity_id=1000 + i, text=f"Text {i}")])
        )

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(save, range(40)))
    assert len(service.store.load(slug).texts) == 40
