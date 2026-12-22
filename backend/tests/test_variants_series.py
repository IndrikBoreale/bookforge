"""A plot variant (M31) reads the series of its original and never writes to it."""

import io
import zipfile

import pytest

from app.audiobook import service as audiobook
from app.audiobook.models import Pronunciation, StoredAudiobook
from app.bible import store as bible_store
from app.clarify import service as clarify
from app.clarify.models import AnswerRequest, ProposedQuestion
from app.errors import AppError
from app.projects import store as projects
from app.series import bible, recap
from app.series import store as series_store
from tests.helpers import series as series_helpers
from tests.helpers.backup import _export, _upload
from tests.helpers.chapters import draft
from tests.helpers.series import write_book
from tests.helpers.variants import make_variant, series_dump
from tests.workflow import accept

series = series_helpers.series
READ_ONLY = "variants.series_read_only"


def code(response) -> str:
    return response.json()["detail"]["code"]


@pytest.fixture
def saga(client, series, project):
    """Volume 1 with a recap, volume 2 (the original), a shared entry; returns volume 2."""
    slug = series["slug"]
    write_book(project["slug"], ["Mara hütet das Licht."])
    recap.set_summary(slug, project["slug"], "Mara fand das Licht.")
    second = client.post(f"/api/series/{slug}/volumes/next", json={"title": "Zweiter Band"}).json()
    client.post(f"/api/series/{slug}/bible", json={"type": "place", "name": "Skarvik"})
    return second["slug"]


@pytest.fixture
def variant(saga):
    return make_variant(saga).slug


def names(slug: str) -> set[str]:
    return {e.name for e in bible.for_project(slug)}


def test_reads_the_series_like_its_original(client, series, saga, variant):
    slug = series["slug"]
    original, copy = projects.get_project(saga), projects.get_project(variant)
    assert (copy.series, copy.volume) == (slug, 2) == (original.series, original.volume)
    client.patch(f"/api/series/{slug}", json={"naming_rules": ["Kurze Namen"]})
    assert projects.get_project(variant).naming_rules == ["Kurze Namen"]
    assert "Mara fand das Licht." in recap.recap_text(copy)
    assert recap.recap_text(copy) == recap.recap_text(original)

    entry = next(e for e in bible.list_entities(slug) if e.name == "Skarvik")
    client.put(
        f"/api/series/{slug}/bible/{entry.id}/overrides/{saga}", json={"description": "Zerstört."}
    )
    assert bible.for_project(variant) == bible.for_project(saga)
    assert next(e for e in bible.for_project(variant) if e.id == entry.id).description == (
        "Zerstört."
    )
    ids = {e.id for e in bible_store.visible_entities(variant)}
    assert -entry.id in ids
    response = client.get(f"/api/series/{slug}/volumes/{variant}/bible")
    assert {e["name"] for e in response.json()} == names(saga)
    # The variant is no volume itself
    assert (
        client.get(f"/api/series/{slug}").json()["volumes"] == series_store.get_series(slug).volumes
    )
    assert variant not in series_store.get_series(slug).volumes


def test_own_settings_stay_in_the_variant(client, series, saga, variant):
    data = client.patch(f"/api/projects/{variant}", json={"naming_rules": ["Eigene"]}).json()
    assert data["series_overrides"] == ["naming_rules"] and data["naming_rules"] == ["Eigene"]
    assert projects.get_project(saga).series_overrides == []
    assert series_store.get_series(series["slug"]).naming_rules == ["Nordische Namen"]


def test_hides_what_the_original_promoted_after_the_branch(client, series, saga):
    slug = series["slug"]
    for name in ("Früh", "Spät"):
        response = client.post(
            f"/api/projects/{saga}/bible",
            json={"type": "term", "name": name, "status": "confirmed"},
        )
        assert response.status_code == 201, response.text
    ids = {e.name: e.id for e in bible_store.list_entities(saga)}
    bible.promote(slug, saga, ids["Früh"])
    variant = make_variant(saga).slug
    bible.promote(slug, saga, ids["Spät"])
    client.post(f"/api/series/{slug}/bible", json={"type": "term", "name": "Handarbeit"})

    assert {"Früh", "Spät", "Handarbeit"} <= names(saga)
    assert "Spät" not in names(variant)
    # Entries that did not come from the original stay visible, also newer ones
    assert {"Früh", "Handarbeit"} <= names(variant)
    assert "Spät" in bible.series_names(saga) and "Spät" not in bible.series_names(variant)
    # Its own copy is still there and can be edited
    [own] = [e for e in bible_store.visible_entities(variant) if e.name == "Spät"]
    assert own.id > 0
    response = client.patch(f"/api/projects/{variant}/bible/{own.id}", json={"aliases": ["Später"]})
    assert response.status_code == 200, response.text


def test_approval_does_not_touch_the_series(client, series, saga, claude):
    client.post(
        f"/api/projects/{saga}/script",
        files=[("files", ("plot.md", b"# Plot\nMara am Hafen."))],
    )
    assert client.post(f"/api/projects/{saga}/script-review/analyze").status_code == 200
    client.post(f"/api/projects/{saga}/chapters", json={"title": "Licht"})
    variant = make_variant(saga, branch_from=1).slug
    before = series_dump(series["slug"])

    draft(client, variant, 1)
    assert client.post(f"/api/projects/{variant}/chapters/1/extract-entities").status_code == 200
    assert accept(client, variant, 1).status_code == 200
    own = {e.name: e.status for e in bible_store.list_entities(variant)}
    assert own.get("Jonas Brekke") == "confirmed"
    assert bible.promote_chapter(variant, 1) is None
    assert series_dump(series["slug"]) == before
    assert bible_store.list_entities(saga) == []


def test_series_writes_are_refused(client, series, saga, variant):
    slug = series["slug"]
    own = client.post(f"/api/projects/{variant}/bible", json={"type": "term", "name": "Eigen"})
    entity = own.json()["id"]
    shared = next(e.id for e in bible.list_entities(slug) if e.name == "Skarvik")
    client.put(f"/api/series/{slug}/bible/{shared}/overrides/{saga}", json={"description": "X"})
    before, yaml = series_dump(slug), series_store.get_series(slug)
    volume, override = f"/api/series/{slug}/volumes/{variant}", f"{shared}/overrides/{variant}"
    responses = [
        client.post(f"{volume}/promote"),
        client.post(f"{volume}/promote/{entity}"),
        client.post(f"{volume}/adopt", json={}),
        client.post(f"{volume}/reset", json={}),
        client.put(f"{volume}/summary", json={"summary": "Neu"}),
        client.post(f"{volume}/summary"),
        client.delete(volume),
        client.put(f"/api/series/{slug}/bible/{override}", json={"description": "Y"}),
        client.delete(f"/api/series/{slug}/bible/{override}"),
    ]
    assert [(r.status_code, code(r)) for r in responses] == [(409, READ_ONLY)] * len(responses)
    assert series_dump(slug) == before and series_store.get_series(slug) == yaml


def test_clarify_answer_about_a_series_entry(client, series, variant):
    client.post(f"/api/projects/{variant}/chapters", json={"title": "Licht"})
    raw = ProposedQuestion(
        question="Steht Skarvik noch?", options=["Ja", "Nein"], entity_name="Skarvik"
    )
    [question] = clarify.store.replace_open(variant, 1, [raw])
    before = series_dump(series["slug"])
    with pytest.raises(AppError) as error:
        clarify.answer(variant, 1, question.id, AnswerRequest(answer="Ja.", target="bible"))
    assert error.value.detail["code"] == READ_ONLY
    assert not clarify.store.get_question(variant, 1, question.id).answer
    saved = clarify.answer(variant, 1, question.id, AnswerRequest(answer="Ja.", target="note"))
    assert saved.answer == "Ja."
    assert series_dump(series["slug"]) == before


def test_membership_is_fixed_while_variants_exist(client, series, project, saga, variant):
    slug = series["slug"]
    before = series_dump(slug)
    for response in (
        client.delete(f"/api/series/{slug}/volumes/{saga}"),
        client.delete(f"/api/series/{slug}"),
    ):
        assert (response.status_code, code(response)) == (409, "variants.exist")
        assert response.json()["detail"]["params"] == {"title": "Zweiter Band"}
    # Nothing was removed halfway, also not the volume before it
    assert series_store.get_series(slug).volumes == [project["slug"], saga]
    assert series_dump(slug) == before
    # A volume without variants may leave
    assert client.delete(f"/api/series/{slug}/volumes/{project['slug']}").status_code == 204


def test_standalone_book_with_variants_cannot_join(client, series):
    other = client.post("/api/projects", json={"title": "Einzelband", "genre": "fantasy"}).json()
    archive = _export(client, other["slug"])
    copy = make_variant(other["slug"], "einzel-variante").slug
    volumes = f"/api/series/{series['slug']}/volumes"
    responses = [
        (client.post(volumes, json={"project": other["slug"]}), "variants.exist"),
        (client.post(volumes, json={"project": copy}), "variants.no_volume"),
        (
            client.post("/api/series", json={"title": "Neu", "from_project": other["slug"]}),
            "variants.exist",
        ),
        (
            client.post("/api/series", json={"title": "Neu", "from_project": copy}),
            "variants.no_volume",
        ),
    ]
    assert [code(r) for r, _ in responses] == [expected for _, expected in responses]
    assert len(client.get("/api/series").json()) == 1
    # A backup from outside a series can still be restored
    response = _upload(client, "/api/backup/import", archive, replace="true")
    assert response.status_code in (200, 201), response.text


def test_restore_cannot_put_a_book_with_variants_into_a_series(client, series, project):
    slug = project["slug"]
    archive = _export(client, slug)  # a volume in this archive
    assert client.delete(f"/api/series/{series['slug']}").status_code == 204
    make_variant(slug)
    response = _upload(client, "/api/backup/import", archive, replace="true")
    assert code(response) == "variants.exist"
    assert client.get("/api/series").json() == []


def test_archive_of_a_variant_holds_no_series(client, saga, variant):
    def series_files(slug):
        with zipfile.ZipFile(io.BytesIO(_export(client, slug))) as zf:
            return [n for n in zf.namelist() if n.startswith("series/")]

    assert series_files(saga)
    assert series_files(variant) == []


def test_lexicon_of_other_volumes_leaves_out_the_original(project, saga, variant):
    for slug, term in ((project["slug"], "Mara"), (saga, "Skarvik")):
        entry = Pronunciation(term=term, spoken=term, ipa="")
        audiobook.store.save(slug, StoredAudiobook(lexicon=[entry]))
    assert [e.term for e in audiobook._other_volumes(variant)] == ["Mara"]
    assert [e.term for e in audiobook._other_volumes(saga)] == ["Mara"]
