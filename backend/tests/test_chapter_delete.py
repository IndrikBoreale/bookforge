"""Deleting a chapter removes its per-chapter data (`@on_chapter_deleted` hooks), so a new
chapter with the same number does not inherit questions, time anchors, states, recaps, a craft
review, an autopilot log or findings. Everything else in the project and in other projects
stays."""

import json
from datetime import UTC, datetime

from app import hooks
from app.autopilot import state as autopilot
from app.autopilot.models import AutopilotRun
from app.beta_readers import reading_store as beta
from app.beta_readers.models import Reaction
from app.bible import store as bible
from app.bible.models import EntityCreate
from app.chapters import store as chapters
from app.clarify import store as clarify
from app.clarify.models import ProposedQuestion
from app.craft import service as craft
from app.craft.service import CraftReview
from app.projects.db import connect
from app.timeline import store as timeline
from app.timeline.models import StateCreate, TimelineUpdate
from tests.helpers.variants import add_rows, files, rows


def _chapter_files(slug: str, number: int) -> None:
    now = datetime.now(UTC)
    craft._save_review(
        slug,
        CraftReview(
            chapter=number, content_hash="x", summary="s", scenes=[], findings=[], created_at=now
        ),
    )
    autopilot._save(slug, AutopilotRun(chapter=number, status="finished", started_at=now))


def _beta_data(slug: str, number: int) -> None:
    beta.save_recap(slug, number, "hash", "Mara zündet das Licht an.")
    reaction = Reaction(persona_id=1, engagement=5, would_continue="yes")
    beta.save_reactions(
        slug, number, [reaction], input_hash="i", text_hash="t", job_id=1, model="m"
    )


def test_a_recreated_chapter_starts_clean(client, project):
    slug = project["slug"]
    url = f"/api/projects/{slug}/chapters"
    assert client.post(url, json={"title": "Eins"}).status_code == 201
    mara = bible.create_entity(slug, EntityCreate(type="character", name="Mara"))
    bible.create_entity(
        slug, EntityCreate(type="place", name="Skarvik", first_chapter=1, status="proposed")
    )
    chapters.add_version(slug, 1, "Mara zündet das Licht an.", "generated")
    question = ProposedQuestion(question="Wer ist Mara?", options=["Die Heldin", "Die Gegnerin"])
    clarify.replace_open(slug, 1, [question])
    timeline.set_entry(slug, 1, TimelineUpdate(time_anchor="Tag 1"))
    timeline.create_state(slug, 1, StateCreate(entity_id=mara.id, location="Leuchtturm"))
    _beta_data(slug, 1)
    # The recap of a later boundary covers chapter 1 too
    add_rows(
        slug, "story_recaps", *({"through": n, "fingerprint": "f", "text": "t"} for n in (1, 5))
    )
    _chapter_files(slug, 1)

    def left() -> dict:
        return {
            "versions": chapters.list_versions(slug, 1),
            "questions": clarify.list_questions(slug, 1),
            "craft review": craft.load_review(slug, 1),
            "autopilot log": autopilot.load_run(slug, 1),
            "time anchor": timeline.get_entry(slug, 1),
            "entity states": timeline.list_states(slug, 1),
            "beta recaps": beta.get_recaps(slug, {1: "hash"}),
            "beta reactions": beta.chapter_rows(slug, 1),
            "story recaps": rows(slug, "SELECT through FROM story_recaps"),
        }

    assert all(left().values())

    assert client.delete(f"{url}/1").status_code == 204
    assert client.post(url, json={"title": "Neu"}).status_code == 201

    assert {name: value for name, value in left().items() if value} == {}
    assert [e.name for e in bible.list_entities(slug)] == ["Mara"]
    # A confirmed anchor of the deleted chapter would refuse the new chapter's proposal
    assert timeline.propose_entry(slug, 1, TimelineUpdate(time_anchor="Tag 9"))


# --- Nothing else changes -----------------------------------------------------------------

# The chapters of the open findings; more cases in test_deleted_chapter_findings.py
FINDINGS = ([1], [2], [1, 2])


def _fill(client, slug: str) -> None:
    """Two chapters with every kind of per-chapter data, partly about the same Bible entries,
    and at least one row in every other table."""
    for number in (1, 2):
        client.post(f"/api/projects/{slug}/chapters", json={"title": f"Kapitel {number}"})
        chapters.add_version(slug, number, f"Text {number}.", "generated")
        if number == 1:
            chapters.mark_approved(slug, 1, "Zusammenfassung")
    mara, jonas = (
        bible.create_entity(slug, EntityCreate(type="character", name=name, first_chapter=2)).id
        for name in ("Mara", "Jonas")
    )
    for number in (1, 2):
        name = f"Vorschlag {number}"
        bible.create_entity(
            slug, EntityCreate(type="place", name=name, first_chapter=number, status="proposed")
        )
        timeline.set_entry(slug, number, TimelineUpdate(time_anchor=f"Tag {number}"))
        for entity_id in (mara, jonas):
            timeline.create_state(slug, number, StateCreate(entity_id=entity_id, location="Hafen"))
        _beta_data(slug, number)
        _chapter_files(slug, number)
    about = {"question": "Wer ist Mara?", "entity_id": mara, "answer": "Die Heldin"}
    add_rows(slug, "chapter_questions", *({"chapter": n, **about} for n in (1, 2)))
    pair = {"a_id": mara, "b_id": jonas, "kind": "love", "proposed": 1}
    add_rows(slug, "relations", *({"chapter": n, **pair} for n in (1, 2)))
    # A confirmed relationship stays, also one that starts in the deleted chapter
    confirmed = {"kind": "family", "proposed": 0}
    add_rows(slug, "relations", *({"chapter": n, **pair, **confirmed} for n in (1, 2)))
    recap = {"fingerprint": "f", "text": "t"}
    add_rows(slug, "story_recaps", *({"through": n, **recap} for n in (1, 2, 4)))
    issue = {"category": "logic", "severity": "high"}
    ids = add_rows(
        slug, "chapter_issues", *({"chapters": json.dumps(c), **issue} for c in FINDINGS)
    )
    assert ids == [1, 2, 3]
    add_rows(slug, "issue_fixes", *({"issue_id": i, "status": "ready"} for i in ids))
    _fill_empty_tables(slug)


def _fill_empty_tables(slug: str) -> None:
    for table, content in _tables(slug).items():
        if content:
            continue
        with connect(slug) as conn:
            columns = conn.execute(f"PRAGMA table_info({table})").fetchall()
        required = [c for c in columns if c["notnull"] and c["dflt_value"] is None and not c["pk"]]
        keys = [c for c in columns if c["pk"] and c["type"] == "TEXT"]
        row = {c["name"]: 2 if c["type"] == "INTEGER" else "x" for c in (*required, *keys)}
        add_rows(slug, table, row or {columns[0]["name"]: 2})


def _tables(slug: str) -> dict[str, list[dict]]:
    """Every row of every table of `project.db`."""
    with connect(slug) as conn:
        names = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        return {
            n["name"]: [dict(r) for r in conn.execute(f"SELECT * FROM {n['name']}")] for n in names
        }


def _belongs_to_chapter_two(table: str, row: dict) -> bool:
    if table == "chapters":
        return row["number"] == 2
    if table == "story_recaps":
        return row["through"] >= 2
    if table == "entities":
        return row["status"] == "proposed" and row["first_chapter"] == 2
    if table == "relations":
        return row["proposed"] == 1 and row["chapter"] == 2
    if table == "chapter_issues":
        return 2 in json.loads(row["chapters"])
    if table == "issue_fixes":
        return 2 in FINDINGS[row["issue_id"] - 1]
    per_chapter = {
        "chapter_versions",
        "chapter_timeline",
        "entity_states",
        "chapter_questions",
        "beta_recaps",
        "beta_reactions",
    }
    return table in per_chapter and row["chapter"] == 2


def test_only_the_data_of_the_deleted_chapter_goes(client, project):
    slug = project["slug"]
    other = client.post("/api/projects", json={"title": "Zweites Buch", "genre": "fantasy"}).json()[
        "slug"
    ]
    for each in (slug, other):
        _fill(client, each)
    tables, contents = _tables(slug), files(slug)
    untouched = _tables(other), files(other)
    assert [t for t, content in tables.items() if not content] == []

    assert client.delete(f"/api/projects/{slug}/chapters/2").status_code == 204

    expected = {
        table: [row for row in content if not _belongs_to_chapter_two(table, row)]
        for table, content in tables.items()
    }
    assert _tables(slug) == expected
    gone = {"craft/chapter-2.json", "autopilot/chapter-2.json"}
    assert gone < contents.keys() and "chapters/01-kapitel-1.md" in contents
    assert files(slug) == {path: data for path, data in contents.items() if path not in gone}
    assert (_tables(other), files(other)) == untouched


def test_cleanup_hooks_are_registered(client):
    names = {f"{fn.__module__}.{fn.__name__}" for fn in hooks._deleted}
    assert {
        "app.clarify.store.delete_for_chapter",
        "app.craft.service.delete_review",
        "app.autopilot.state.delete_log",
        "app.timeline.store.delete_for_chapter",
        "app.beta_readers.reading_store.delete_for_chapter",
        "app.generation.recap.delete_for_chapter",
        "app.autofix.store.clean_up_findings",
    } <= names
    after_approval = {f"{fn.__module__}.{fn.__name__}" for fn in hooks._approved_deleted}
    assert "app.outline.tracking.forget_deleted" in after_approval
