"""Overview (M33): what waits for the author, and that the page only reads."""

from datetime import UTC, datetime

from app.bible import store as bible
from app.bible.models import EntityCreate
from app.chapters import store as chapters
from app.llm import client as llm
from app.prefill import store as prefill
from app.prefill.models import PrefillSuggestions
from app.projects import store as projects
from app.relations import store as relations
from app.relations.models import RelationInput
from app.timeline import script
from app.timeline import store as timeline
from app.timeline.models import ScriptEventInput, StateCreate, TimelineUpdate
from tests.helpers import overview as helper
from tests.helpers.overview import (
    add_chapter,
    add_finding,
    overview,
)
from tests.helpers.variants import dump, files, make_variant

slug, translation = helper.slug, helper.translation


# --- Waiting for the author ----------------------------------------------------------------


def waiting(client, slug: str) -> dict[str, int]:
    return {row["kind"]: row["count"] for row in overview(client, slug)["waiting"]}


def fill_waiting(slug: str) -> None:
    ids = [
        bible.create_entity(slug, EntityCreate(type="character", name=n, status=s)).id
        for n, s in (("Mara", "confirmed"), ("Jonas", "confirmed"), ("Orden", "proposed"))
    ]
    add_chapter(slug)
    add_chapter(slug)
    for number in (1, 2):
        timeline.create_state(
            slug, number, StateCreate(entity_id=ids[0], location="Hafen", status="proposed")
        )
        relations.create(
            slug,
            RelationInput(a_id=ids[0], b_id=ids[1], kind="work", chapter=number, proposed=True),
        )
        add_finding(slug, number)
    timeline.set_entry(slug, 1, TimelineUpdate(time_anchor="Herbst", status="proposed"))
    timeline.set_entry(slug, 2, TimelineUpdate(time_anchor="Winter", status="confirmed"))
    script.save_events(slug, [ScriptEventInput(event="Sturm", status="proposed")])
    prefill.save(
        slug,
        PrefillSuggestions(
            source="script",
            created_at=datetime.now(UTC),
            fields={"author": "Ada", "subtitle": "Roman"},
        ),
    )


def test_what_waits_for_the_author(client, slug):
    fill_waiting(slug)
    # Timeline: two states, two relationships, one time anchor, one event of the script
    assert waiting(client, slug) == {"bible": 1, "timeline": 6, "findings": 2, "book_info": 2}


def test_what_waits_in_a_variant_leaves_out_the_shared_chapters(client, slug):
    fill_waiting(slug)
    variant = make_variant(slug, branch_from=2).slug
    # Shared chapters cannot be changed there: they would wait forever
    assert waiting(client, variant) == {"bible": 1, "timeline": 3, "findings": 1, "book_info": 2}


def test_only_what_a_translation_has_a_page_for_waits_there(client, translation):
    chapters.ensure_chapter(translation, 1)
    add_finding(translation, 1)
    bible.create_entity(translation, EntityCreate(type="term", name="Order", status="proposed"))
    assert waiting(client, translation) == {"bible": 1}


# --- It only reads -------------------------------------------------------------------------


def test_the_overview_changes_nothing_and_never_asks_claude(client, slug):
    def refuse(**_kwargs):
        raise AssertionError("the overview asked Claude")

    llm.set_llm(refuse)
    llm.set_stream_llm(refuse)
    fill_waiting(slug)
    # A review and a text that a restart cut off: whoever lists them records that, not this page
    folder = projects.project_dir(slug) / "jobs"
    folder.mkdir()
    now = datetime.now(UTC).isoformat()
    job = f'"status": "running", "started_at": "{now}"'
    (folder / "book_review.json").write_text(
        f'{{"kind": "book_review", "project": "{slug}", {job}}}', "utf-8"
    )
    (folder / "writing.json").write_text(f'{{"runs": {{"2": {{"chapter": 2, {job}}}}}}}', "utf-8")
    before = dump(slug), files(slug)
    assert overview(client, slug)["step"]["code"] == "fix_findings"
    assert (dump(slug), files(slug)) == before


def test_an_unknown_project(client):
    response = client.get("/api/projects/nirgends/overview")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "project.not_found"
