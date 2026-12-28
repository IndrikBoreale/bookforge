"""Overview (M33): the next step of a book, one test per rule of docs/features/guided-ui.md plus
their order."""

import threading
import time

import pytest

from app.autopilot import state as autopilot
from app.bible import store as bible
from app.bible.models import EntityCreate
from app.book import review
from app.chapters import issues
from app.chapters import store as chapters
from app.errors import AppError
from app.generation import pipeline
from app.jobs import runner
from app.llm import client as llm
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import ProjectUpdate
from app.timeline import script as script_timeline
from app.timeline import store as timeline
from app.timeline.models import ScriptEventInput, TimelineUpdate
from tests.fixtures import PLOT
from tests.helpers import overview as helper
from tests.helpers.chapters import EMPTY_SCRIPT_ANALYSIS
from tests.helpers.llm import FakeBatch, FakeLLM
from tests.helpers.overview import (
    add_chapter,
    add_finding,
    add_outline,
    add_report,
    add_script,
    analyze,
    approve_again,
    overview,
    step,
)
from tests.helpers.variants import make_variant

slug, translation = helper.slug, helper.translation


# --- The rules, in their order -------------------------------------------------------------


def test_1_finished(client, slug):
    add_chapter(slug, "planned")
    projects.update_project(slug, ProjectUpdate(finished=True))
    with pipeline.chapter_guard(slug, 1, "draft"):  # Comes before rule 2, too
        assert step(client, slug) == ("finished", None)


def test_2_claude_is_writing(client, slug):
    add_script(client, slug)  # Rule 4 would apply
    add_chapter(slug)
    add_chapter(slug, "plan_approved")
    with pipeline.chapter_guard(slug, 2, "draft"):
        assert step(client, slug) == ("writing", 2)
    assert step(client, slug) == ("analyze_script", None)


def test_2_the_autopilot_writes_as_well(client, slug):
    add_chapter(slug, "review_pending")
    autopilot.begin(slug, 1)
    try:
        assert step(client, slug) == ("writing", 1)
    finally:
        autopilot.end(slug, 1)
    assert step(client, slug) == ("chapter_check", 1)


def test_2_only_writing_counts(client, slug):
    add_chapter(slug, "auto_checked")
    with pipeline.chapter_guard(slug, 1, "approve"):
        assert step(client, slug) == ("chapter_approval", 1)


def test_3_a_new_book_starts_with_the_script_or_without_one(client, slug):
    found = overview(client, slug)
    assert found["step"] == {
        "code": "upload_script",
        "chapter": None,
        "count": 0,
        "by_hand": 1,
        "original": None,
        "report_unreadable": False,
    }
    assert found["chapters"] == found["waiting"] == []


def test_3_not_with_an_outline_or_a_chapter(client, slug):
    add_outline(slug, 1)
    assert step(client, slug)[0] == "add_script"
    add_chapter(slug, "planned")
    assert step(client, slug) == ("chapter_plan", 1)


def test_4_the_script_has_to_be_analysed(client, slug):
    add_script(client, slug)
    assert step(client, slug) == ("analyze_script", None)
    analyze(client, slug)
    assert step(client, slug) == ("create_outline", None)
    # Changed: before an open chapter, too
    add_chapter(slug, "planned")
    add_script(client, slug, "# Plot\nAnders.")
    assert step(client, slug) == ("analyze_script", None)


def test_4_open_points_of_the_script(client, slug):
    add_script(client, slug, PLOT)
    quotes = [{"file": "plot.md", "quote": q} for q in ("Mara ist 30 Jahre alt", "Skarvik")]
    point = {"topic": "Alter", "explanation": "30 oder 45?", "passages": quotes, "options": []}
    answer = {**EMPTY_SCRIPT_ANALYSIS, "contradictions": [point]}
    FakeLLM({"contradictions": answer}).install()
    review = client.post(f"/api/projects/{slug}/script-review/analyze").json()
    found = overview(client, slug)["step"]
    assert (found["code"], found["count"]) == ("resolve_script", 1)
    open_point = f"contradictions/{review['analysis']['contradictions'][0]['id']}"
    client.post(f"/api/projects/{slug}/script-review/{open_point}/dismiss")
    assert step(client, slug) == ("create_outline", None)


@pytest.mark.parametrize(
    ("status", "code"),
    [
        ("planned", "chapter_plan"),
        ("plan_approved", "chapter_draft"),
        ("review_pending", "chapter_check"),
        ("auto_checked", "chapter_approval"),
    ],
)
def test_5_the_first_open_chapter_with_its_step(client, slug, status, code):
    add_chapter(slug)
    add_chapter(slug, status)
    add_chapter(slug, "planned")
    add_finding(slug, 1)
    assert step(client, slug) == (code, 2)


def test_5_a_chapter_opened_again_comes_first(client, slug):
    add_chapter(slug)
    add_chapter(slug, "planned")
    chapters.unlock_for_fix(slug, 1)
    assert step(client, slug) == ("chapter_check", 1)


def test_6_an_analysed_script_without_an_outline(client, book):
    assert step(client, book) == ("create_outline", None)


def test_7_requirements_come_one_by_one_then_the_chapters(client, slug):
    add_outline(slug, 2)
    found = overview(client, slug)["step"]
    assert (found["code"], found["by_hand"]) == ("add_script", 1)
    add_script(client, slug)
    analyze(client, slug)
    assert step(client, slug)[0] == "fill_bible"
    bible.create_entity(slug, EntityCreate(type="character", name="Mara"))
    found = overview(client, slug)["step"]
    assert (found["code"], found["by_hand"]) == ("fill_timeline", 1)
    add_chapter(slug)
    timeline.set_entry(slug, 1, TimelineUpdate(time_anchor="Herbst"))
    found = overview(client, slug)["step"]
    assert (found["code"], found["count"], found["by_hand"]) == ("plan_chapters", 1, None)


def test_7_an_event_added_on_the_timeline_page_is_enough(client, slug):
    """The script says nothing about time and there is no chapter: that page has nothing else."""
    add_outline(slug, 2)
    add_script(client, slug)
    analyze(client, slug)
    bible.create_entity(slug, EntityCreate(type="character", name="Mara"))
    assert step(client, slug)[0] == "fill_timeline"
    for event in (
        ScriptEventInput(event="Sturm", time_anchor="Herbst", status="proposed"),
        ScriptEventInput(event="Sturm"),  # Says nothing about time
    ):
        script_timeline.save_events(slug, [event])
        assert step(client, slug)[0] == "fill_timeline"
        assert client.post(f"/api/projects/{slug}/chapters/planning").status_code == 409
    script_timeline.save_events(slug, [ScriptEventInput(event="Sturm", time_anchor="Herbst")])
    assert step(client, slug)[0] == "plan_chapters"
    created = client.post(f"/api/projects/{slug}/chapters/planning")
    assert len(created.json()) == 2, created.text


def test_7_a_gap_in_the_numbers_is_no_missing_chapter(client, slug):
    for _ in range(3):
        add_chapter(slug)
    with connect(slug) as conn:
        conn.execute("DELETE FROM chapters WHERE number = 2")
    # New chapters come after the highest number
    assert overview(client, slug)["step"]["by_hand"] == 4
    add_outline(slug, 3)
    assert step(client, slug)[0] == "review_book"
    add_outline(slug, 4)
    assert overview(client, slug)["step"]["by_hand"] == 4


def test_7_by_hand_means_the_next_chapter(client, slug):
    add_outline(slug, 3)
    add_chapter(slug)
    assert overview(client, slug)["step"]["by_hand"] == 2


def test_8_a_plot_variant_is_compared_and_adopted(client, slug):
    add_chapter(slug)
    add_chapter(slug)
    variant = make_variant(slug).slug
    assert step(client, variant) == ("adopt_variant", None)
    # Before rule 11, after rule 5; the original goes on with rule 11
    add_chapter(variant, "planned")
    assert step(client, variant) == ("chapter_plan", 3)
    assert step(client, slug)[0] == "review_book"


def test_8_not_without_the_original(client, slug, monkeypatch):
    add_chapter(slug)
    variant = make_variant(slug).slug
    stored = projects.stored
    monkeypatch.setattr(projects, "stored", lambda s: None if s == slug else stored(s))
    assert step(client, variant)[0] == "review_book"


def test_9_a_running_review_is_not_suggested_again(client, slug):
    add_chapter(slug)
    add_finding(slug, 1)  # Also before open findings: the review may replace them
    release = threading.Event()
    runner.start("book_review", slug, 1, "review", lambda _job: release.wait(10))
    try:
        assert step(client, slug)[0] == "review_running"
    finally:
        release.set()
    deadline = time.monotonic() + 10
    while runner.is_running("book_review", slug):
        assert time.monotonic() < deadline
        time.sleep(0.01)
    assert step(client, slug)[0] == "fix_findings"


def test_10_open_findings_come_before_the_next_review(client, slug):
    add_chapter(slug)
    add_chapter(slug)
    add_report(slug, 1, 2)
    for number in (1, 2):
        add_finding(slug, number)
    found = overview(client, slug)["step"]
    assert (found["code"], found["count"], found["by_hand"]) == ("fix_findings", 2, 3)
    # One is fixed and its chapter approved again: no review before the other one is done
    first, second = issues.list_issues(slug)
    approve_again(slug, 1)
    issues.set_status(slug, first.id, "fixed")
    found = overview(client, slug)["step"]
    assert (found["code"], found["count"]) == ("fix_findings", 1)
    issues.set_status(slug, second.id, "dismissed")
    assert step(client, slug)[0] == "review_book"


@pytest.mark.parametrize("status", ["fixed", "dismissed"])
def test_10_a_closed_finding_is_no_step_and_does_not_wait(client, slug, status):
    add_chapter(slug)
    add_report(slug, 1)
    add_finding(slug, 1)
    issues.set_status(slug, issues.list_issues(slug)[0].id, status)
    found = overview(client, slug)
    assert (found["step"]["code"], found["waiting"]) == ("export", [])


def test_11_the_whole_book_is_reviewed_after_the_last_approval(client, slug):
    add_chapter(slug)
    assert step(client, slug)[0] == "review_book"
    add_report(slug, 1)
    assert step(client, slug)[0] == "export"
    add_chapter(slug)
    assert step(client, slug)[0] == "review_book"


def test_11_a_chapter_approved_again_after_the_review(client, slug):
    add_chapter(slug)
    add_chapter(slug)
    add_report(slug, 1, 2)
    assert step(client, slug)[0] == "export"
    approve_again(slug, 1)
    assert step(client, slug)[0] == "review_book"


def test_11_a_review_that_began_before_a_chapter_does_not_cover_it(client, slug):
    add_chapter(slug)
    add_chapter(slug)
    add_report(slug, 1)
    assert step(client, slug)[0] == "review_book"


def test_11_only_a_review_with_claude_counts(client, slug):
    add_chapter(slug)

    def fails(**_kwargs):
        raise AppError(502, "llm.unavailable")

    llm.set_llm(fails)
    assert review.run_review(slug).continuity_error
    assert step(client, slug)[0] == "review_book"
    review.run_review(slug, with_continuity=False)
    assert step(client, slug)[0] == "review_book"
    FakeLLM({"findings": {"findings": []}}).install()
    review.run_review(slug)
    assert step(client, slug)[0] == "export"


def test_11_a_text_changed_while_the_review_runs_is_not_reviewed(client, slug):
    add_chapter(slug)

    def answer(_call):
        approve_again(slug, 1)
        return {"findings": []}

    FakeLLM({"findings": answer}).install()
    review.run_review(slug)
    assert step(client, slug)[0] == "review_book"


def test_11_a_report_from_before_the_reading_time_was_stored_counts(client, slug):
    add_chapter(slug)
    add_report(slug, 1)
    with connect(slug) as conn:
        conn.execute("UPDATE book_reports SET data = json_remove(data, '$.read_at')")
    assert step(client, slug)[0] == "export"


def test_12_otherwise_export(client, slug):
    add_chapter(slug)
    add_report(slug, 1)
    found = overview(client, slug)["step"]
    # Without an outline nothing says that the book is complete
    assert (found["code"], found["by_hand"]) == ("export", 2)
    add_outline(slug, 1)
    found = overview(client, slug)["step"]
    assert (found["code"], found["by_hand"]) == ("export", None)


# --- Translations --------------------------------------------------------------------------


def test_a_translation_starts_with_translating(client, translation):
    assert step(client, translation) == ("translate", None)


def test_a_translation_goes_chapter_by_chapter_to_the_export(client, slug, translation):
    chapters.ensure_chapter(translation, 1)
    assert step(client, translation) == ("chapter_draft", 1)
    with pipeline.chapter_guard(translation, 1, "draft"):
        assert step(client, translation) == ("writing", 1)
    # Both states after the draft lead to the approval: its check is optional
    chapters.add_version(translation, 1, "Mara kept the light.", "translated")
    assert step(client, translation) == ("chapter_approval", 1)
    chapters.mark_approved(translation, 1, "Summary")
    add_finding(translation, 1)  # Neither a review nor fixes, no planning
    found = overview(client, translation)["step"]
    assert (found["code"], found["by_hand"]) == ("export", None)
    add_chapter(slug)  # The original goes on
    assert step(client, translation) == ("translate", None)
    projects.update_project(translation, ProjectUpdate(finished=True))
    assert step(client, translation) == ("finished", None)


def test_only_approved_chapters_of_the_original_are_translated(client, slug, translation):
    chapters.ensure_chapter(translation, 1)
    chapters.add_version(translation, 1, "Mara kept the light.", "translated")
    chapters.mark_approved(translation, 1, "Summary")
    add_chapter(slug, "auto_checked")
    assert step(client, translation)[0] == "export"
    chapters.mark_approved(slug, 2, "Zusammenfassung")
    assert step(client, translation)[0] == "translate"


def test_a_running_translation_is_not_suggested_again(client, translation):
    book = {"title": "Fog", "subtitle": "", "acknowledgements": "", "about_author": ""}
    chapter = {"title": "", "text": "Mara kept the light."}
    batch = FakeBatch(lambda key, _: book if key == "book" else chapter, status="wait")
    batch.install()
    assert client.post(f"/api/projects/{translation}/translation/start").status_code == 200
    assert step(client, translation) == ("translation_running", None)
    client.get(f"/api/projects/{translation}/translation/job")
    assert step(client, translation) == ("translation_running", None)
    batch.status = "ended"
    client.get(f"/api/projects/{translation}/translation/job")
    assert step(client, translation) == ("chapter_approval", 1)
