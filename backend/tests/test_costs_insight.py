import pytest

from app.chapters import store as chapters
from app.db import connect
from app.projects import store as projects
from tests.helpers.usage_rows import call, outline, translation_of, written_chapters
from tests.helpers.variants import make_variant


def insight(client, slug):
    response = client.get(f"/api/projects/{slug}/costs/insight")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def slug(project):
    return project["slug"]


# --- Per call profile ------------------------------------------------------------------


def test_usage_per_profile_with_typical_duration(client, slug):
    for ms in (1000, 3000, 20_000):
        call(slug, 1.0, profile="draft", duration_ms=ms, cache_read_tokens=300, input_tokens=100)
    call(slug, 0.5, profile="craft", duration_ms=900_000, batch=True)
    call(slug, 0.25, profile=None, action="draft")
    call(slug, 0.25, profile=None, action="approval")

    rows = {r["key"]: r for r in insight(client, slug)["by_profile"]}

    assert rows["draft"]["calls"] == 3
    assert rows["draft"]["cost_usd"] == pytest.approx(3.0, abs=0.01)
    assert rows["draft"]["cache_read_tokens"] == 900
    assert rows["draft"]["duration_ms"] == 3000  # The median, not the mean
    assert rows["craft"]["duration_ms"] is None  # A batch takes as long as the whole batch
    assert rows[""]["calls"] == 2  # From before profiles were recorded: one group


def test_usage_per_profile_over_all_projects(client, slug):
    call(slug, 1.0)
    call(None, 2.0, profile="prefill", action="prefill")

    rows = client.get("/api/costs/insight").json()["by_profile"]

    assert [r["key"] for r in rows] == ["prefill", "draft"]


# --- Projection ------------------------------------------------------------------------


def three_chapters(slug, costs=(1.0, 2.0, 3.0), planned=10):
    written_chapters(slug, len(costs))
    outline(slug, planned)
    for n, usd in enumerate(costs, start=1):
        call(slug, usd, chapter=n)


def test_projection_from_cost_per_written_chapter(client, slug):
    three_chapters(slug)
    # Work on the whole book is paid once, not once per chapter
    call(slug, 5.0, profile="outline_generate", action="outline")
    call(slug, 4.0, profile="book_review", action="review")

    result = insight(client, slug)["projection"]

    assert result["state"] == "ok"
    assert result["basis_chapters"] == 3
    assert result["per_chapter_usd"] == pytest.approx(2.0)
    assert result["remaining_chapters"] == 7
    # Seven chapters at the quartiles of 1, 2 and 3
    assert result["low_usd"] == pytest.approx(10.5)
    assert result["high_usd"] == pytest.approx(17.5)
    assert result["spent_usd"] == pytest.approx(15.0)
    assert result["total_low_usd"] == pytest.approx(25.5)
    assert result["total_high_usd"] == pytest.approx(32.5)


def test_projection_keeps_a_range_when_chapters_cost_the_same(client, slug):
    three_chapters(slug, costs=(2.0, 2.0, 2.0), planned=4)

    result = insight(client, slug)["projection"]

    assert (result["low_usd"], result["high_usd"]) == (pytest.approx(1.7), pytest.approx(2.3))


def test_projection_ignores_chapters_without_recorded_writing(client, slug):
    written_chapters(slug, 5)
    outline(slug, 8)
    # Chapters 1 and 2 were written before costs were recorded; checking them was recorded
    call(slug, 0.1, chapter=1, profile="craft", action="craft")
    call(slug, 0.1, chapter=2, profile=None, action="approval")
    for n in (3, 4, 5):
        call(slug, 2.0, chapter=n, profile=None)  # Rows without a profile count by their action

    result = insight(client, slug)["projection"]

    assert result["basis_chapters"] == 3
    assert result["per_chapter_usd"] == pytest.approx(2.0)
    assert result["remaining_chapters"] == 3


@pytest.mark.parametrize(
    ("written", "planned", "state"),
    [(2, 10, "too_few"), (3, 0, "no_outline"), (3, 3, "complete")],
)
def test_projection_says_why_there_is_no_number(client, slug, written, planned, state):
    written_chapters(slug, written)
    if planned:
        outline(slug, planned)
    for n in range(1, written + 1):
        call(slug, 1.0, chapter=n)

    result = insight(client, slug)["projection"]

    assert result["state"] == state
    assert result["low_usd"] is None and result["high_usd"] is None


# --- Unusually expensive calls ---------------------------------------------------------


def test_note_on_an_unusually_expensive_call(client, slug):
    for _ in range(8):
        call(slug, 0.5, chapter=1)
    call(slug, 2.5, chapter=4)

    notes = insight(client, slug)["unusual"]

    assert len(notes) == 1
    assert (notes[0]["chapter"], notes[0]["profile"]) == (4, "draft")
    assert notes[0]["cost_usd"] == pytest.approx(2.5)
    assert notes[0]["usual_usd"] == pytest.approx(0.5)


def test_no_note_on_little_data_or_small_amounts(client, slug):
    # Too few calls of this function
    for _ in range(3):
        call(slug, 0.5)
    call(slug, 5.0)
    # Many times the usual, but cents
    for _ in range(10):
        call(slug, 0.01, profile="entity_extraction", action="entities")
    call(slug, 0.1, profile="entity_extraction", action="entities")

    assert insight(client, slug)["unusual"] == []


def test_batch_calls_are_compared_among_themselves(client, slug):
    # Together, the many cheap batch calls would make every direct one stand out
    for _ in range(20):
        call(slug, 0.1, profile="craft", batch=True)
    for _ in range(8):
        call(slug, 0.6, profile="craft")

    assert insight(client, slug)["unusual"] == []


def test_each_model_is_compared_by_itself(client, slug):
    for _ in range(8):
        call(slug, 0.2)
    for _ in range(3):
        call(slug, 2.0, model="claude-fable-5-2")

    assert insight(client, slug)["unusual"] == []


def test_a_fresh_cache_entry_makes_no_note(client, slug):
    for _ in range(8):
        call(slug, 0.1, cache_read_tokens=100_000)
    # The first draft of a session writes the entry instead of reading it: USD 0.80 more
    call(slug, 0.1, cache_write_tokens=100_000)

    assert insight(client, slug)["unusual"] == []


def test_the_note_shows_the_values_it_compared(client, slug):
    # Mostly first calls of a session: USD 0.91 billed, 0.21 had the cache been there
    for _ in range(8):
        call(slug, 0.1808, cache_write_tokens=145_833)
    for _ in range(3):
        call(slug, 0.21)
    call(slug, 0.64)  # 32,000 output tokens

    notes = insight(client, slug)["unusual"]

    assert [round(n["cost_usd"], 2) for n in notes] == [0.64]
    assert notes[0]["usual_usd"] == pytest.approx(0.21, abs=0.001)


def test_only_recent_calls_are_noted(client, slug):
    for _ in range(8):
        call(slug, 0.5)
    call(slug, 2.5, chapter=2)
    with connect() as conn:
        conn.execute("UPDATE llm_usage SET created_at = '2020-01-01' WHERE chapter = 2")

    assert insight(client, slug)["unusual"] == []


# --- Variants, translations and accepted chapters --------------------------------------


def test_a_variant_is_named_and_its_outlook_says_what_it_covers(client, slug):
    variant = make_variant(slug).slug
    for _ in range(8):
        call(slug, 0.5)
    call(variant, 2.5)

    book, own = insight(client, slug), insight(client, variant)

    assert [n["variant"] for n in book["unusual"]] == [variant]
    assert sum(r["calls"] for r in book["by_profile"]) == 9
    assert sum(r["calls"] for r in own["by_profile"]) == 1
    assert (book["projection"]["variant"], own["projection"]["variant"]) == (False, True)


def test_a_translation_is_projected_from_the_originals_chapters(client, slug):
    written_chapters(slug, 8)
    translation = translation_of(slug)
    for n in (1, 2, 3):
        chapters.ensure_chapter(translation, n)
        chapters.add_version(translation, n, "Mara climbed up to the lighthouse.", "translated")
        call(translation, 0.5, chapter=n, profile="translation_chapter", action="translation")

    result = insight(client, translation)["projection"]

    assert (result["state"], result["basis_chapters"], result["remaining_chapters"]) == ("ok", 3, 5)


def test_a_translation_without_its_original_has_nothing_planned(client, slug):
    translation = translation_of(slug)
    # As after copying only the translation to another computer
    projects.set_translation_of(translation, "not-on-this-computer")

    result = insight(client, translation)["projection"]

    assert result["state"] == "no_outline"


def test_accepted_chapters_come_first(client, slug):
    written_chapters(slug, 4)
    outline(slug, 6)
    for n, usd in enumerate((2.0, 2.0, 2.0, 0.1), start=1):
        call(slug, usd, chapter=n)
    for n in (1, 2, 3):
        chapters.mark_approved(slug, n, "Summary.")

    result = insight(client, slug)["projection"]

    assert result["basis_chapters"] == 3
    assert result["per_chapter_usd"] == pytest.approx(2.0)
