import pytest

from tests.helpers.usage_rows import call, outline, written_chapters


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
    for _ in range(8):
        call(slug, 0.5, profile="craft", batch=True)
    for _ in range(8):
        call(slug, 1.0, profile="craft")

    assert insight(client, slug)["unusual"] == []
