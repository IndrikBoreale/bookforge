"""Context budget: rolling story recap, Bible selection and the chunked book review."""

import pytest

from app.bible import store as bible
from app.bible.models import EntityCreate, EntityUpdate
from app.book import review, review_batch, review_chunks
from app.book.review import _Findings
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.generation import bible_select, context, recap
from app.generation.prompts import T
from app.projects import store as projects
from app.projects.models import ContextBudget, ProjectUpdate
from tests.helpers.llm import FakeBatch, FakeLLM
from tests.helpers.long_book import big_bible, write_book
from tests.helpers.usage_rows import measured

RECAP_KEY = T["de"]["recap_system"][:40]


@pytest.fixture
def slug(project):
    slug = project["slug"]
    projects.update_project(
        slug, ProjectUpdate(context=ContextBudget(recent_chapters=2, recap_every=3))
    )
    return slug


def _recaps(fake: FakeLLM) -> list[dict]:
    return [c for c in fake.calls if RECAP_KEY in str(c["system"])]


def test_recap_replaces_older_summaries_and_is_refreshed_every_k_chapters(slug):
    write_book(slug, 12, words=20)
    fake = FakeLLM({RECAP_KEY: lambda call: f"RECAP{len(_recaps(fake))}"}, strict=True).install()
    project = projects.get_project(slug)
    # Chapter 9: chapters 7-8 in full, 1-6 condensed (boundaries 3 and 6)
    assert recap.boundary(project, 9) == 6
    assert recap.refresh(slug, 9) == 2
    text = context.chapter_context(project, 9, include_examples=False)
    assert "RECAP2" in text and "bis Kapitel 6" in text
    assert "Zusammenfassung von Kapitel 7" in text and "Zusammenfassung von Kapitel 8" in text
    assert "Zusammenfassung von Kapitel 6" not in text
    # The next chapter keeps the same recap; a new one only after another K chapters
    assert recap.refresh(slug, 10) == 0 and recap.refresh(slug, 11) == 0
    assert recap.refresh(slug, 12) == 1
    assert recap.boundary(project, 12) == 9
    # Within N chapters there is no recap at all
    assert "RECAP" not in context.chapter_context(project, 3, include_examples=False)


def test_changed_earlier_summary_makes_the_recap_stale(slug):
    write_book(slug, 9, words=20)
    fake = FakeLLM({RECAP_KEY: "RECAP"}, strict=True).install()
    recap.refresh(slug, 9)
    project = projects.get_project(slug)
    with chapters.connect(slug) as conn:
        conn.execute("UPDATE chapters SET summary = 'Neu erzählt.' WHERE number = 2")
    # Stale: every summary goes in full until the next refresh
    text = context.chapter_context(project, 9, include_examples=False)
    assert "RECAP" not in text and "Neu erzählt." in text
    fake.calls.clear()
    recap.refresh_after_approval(slug, 8)
    assert len(_recaps(fake)) == 2  # both boundaries cover chapter 2
    assert "RECAP" in context.chapter_context(project, 9, include_examples=False)


def test_bible_selection_is_deterministic_and_keeps_always_included_entries(slug):
    write_book(slug, 2, words=20)
    big_bible(slug)
    pinned = bible.create_entity(
        slug, EntityCreate(type="term", name="Nebelpakt", description="Weltregel")
    )
    bible.update_entity(slug, pinned.id, EntityUpdate(always_include=True))
    bible.create_entity(slug, EntityCreate(type="character", name="Anna Weber"))
    chapters.create_chapter(slug, ChapterCreate(brief="Annas Plan und Figur07 am Hafen"))
    project = projects.get_project(slug)
    first = context.chapter_bible_text(project, 3)
    assert first == context.chapter_bible_text(project, 3)
    assert "**Nebelpakt**" in first and "**Anna Weber**" in first and "**Figur07**" in first
    assert "**Figur08**" not in first
    # Blocks for a chapter carry the selection, others the whole Bible
    assert "**Figur08**" not in "".join(context.system_blocks(project, 3))
    assert "**Figur08**" in "".join(context.system_blocks(project))


def test_small_bible_goes_in_whole(slug):
    write_book(slug, 1, words=20)
    bible.create_entity(slug, EntityCreate(type="place", name="Skarvik"))
    project = projects.get_project(slug)
    assert "**Skarvik**" in context.chapter_bible_text(project, 1)
    assert len(context.bible_text(slug, "de")) < bible_select.FULL_BIBLE_CHARS


FINDING = {
    "category": "contradiction",
    "severity": "high",
    "chapters": [1, 3],
    "quote": "Wort1x1",
    "quotes": [{"chapter": 1, "quote": "Wort1x1"}, {"chapter": 3, "quote": "Wort3x1"}],
    "explanation": "Widerspruch.",
    "suggestion": "Angleichen.",
    "options": ["A", "B"],
}
PART = {"findings": [], "flags": [{"chapter": 1, "quote": "Wort1x1", "note": "Augenfarbe"}]}


def test_long_book_review_runs_per_part_and_keeps_the_report_shape(client, slug, monkeypatch):
    write_book(slug, 4, words=300)
    monkeypatch.setattr(review_chunks, "PART_WORDS", 1200)
    monkeypatch.setattr(review_chunks, "SINGLE_CALL_TOKENS", 1000)
    fake = FakeLLM({review_chunks._PartReview: PART, _Findings: {"findings": [FINDING]}}).install()
    report = client.post(f"/api/projects/{slug}/book/review", json={"continuity": True}).json()
    assert report["continuity"][0]["quotes"][1] == {"chapter": 3, "quote": "Wort3x1"}
    assert report["chapters"] == [1, 2, 3, 4] and len(report["drift"]) == 4
    parts = fake.calls_for(review_chunks._PartReview)
    assert len(parts) == 2 and len(fake.calls_for(_Findings)) == 1
    # No call carries the whole manuscript; the synthesis sees the flagged passages
    assert "Wort1x5" in parts[0]["prompt"] and "Wort3x5" not in parts[0]["prompt"]
    (synthesis,) = fake.calls_for(_Findings)
    assert "Augenfarbe" in synthesis["prompt"] and "Wort1x5" not in synthesis["prompt"]


def test_book_below_the_threshold_keeps_the_single_call(client, slug, monkeypatch):
    write_book(slug, 4, words=300)
    monkeypatch.setattr(review_chunks, "PART_WORDS", 1200)
    fake = FakeLLM({_Findings: {"findings": [FINDING]}}, strict=True).install()
    report = client.post(f"/api/projects/{slug}/book/review", json={"continuity": True}).json()
    assert len(report["continuity"]) == 1 and len(fake.calls) == 1


def test_the_measured_characters_per_token_decide_about_the_split(client, slug, monkeypatch):
    write_book(slug, 4, words=300)
    monkeypatch.setattr(review_chunks, "PART_WORDS", 1200)
    book = [(n, "", chapters.current_content(slug, n)) for n in range(1, 5)]
    # Between the two: 2.0 characters per token are above the limit, 3.5 below
    chars = sum(len(text) for _n, _title, text in book)
    monkeypatch.setattr(review_chunks, "SINGLE_CALL_TOKENS", chars // 3)
    assert review_chunks.needs_parts(book, "", slug)
    measured(slug, 3.5)
    assert not review_chunks.needs_parts(book, "", slug)


@pytest.mark.parametrize("parts_first", [False, True])
def test_a_kept_batch_goes_on_although_the_measured_value_changed(
    client, slug, monkeypatch, parts_first
):
    """The other way would pay for the book once more."""
    write_book(slug, 4, words=300)
    monkeypatch.setattr(review_chunks, "PART_WORDS", 1200)
    monkeypatch.setattr(review_batch, "POLL_SECONDS", 0)
    book = [(n, "", chapters.current_content(slug, n)) for n in range(1, 5)]

    class Stop(Exception):
        pass

    def stop(_phase, _done):
        raise Stop

    batch = FakeBatch(
        lambda custom_id, params: PART if "part" in custom_id else {"findings": [FINDING]},
        status="in_progress",
    ).install()
    monkeypatch.setattr(review_chunks, "needs_parts", lambda *args: parts_first)
    with pytest.raises(Stop):
        review.continuity(slug, book, review_batch.waiting(stop, lambda custom_id: True))
    monkeypatch.setattr(review_chunks, "needs_parts", lambda *args: not parts_first)
    batch.status = "ended"
    going_on = review_batch.waiting(lambda phase, done: None, lambda custom_id: True)
    assert review.continuity(slug, book, going_on)
    sent = [r["custom_id"] for requests in batch.batches for r in requests]
    parts = ["book-review-part-1", "book-review-part-2"]
    assert sent == [*(parts if parts_first else []), "book-review"]


def test_long_book_review_as_batch(client, slug, monkeypatch):
    write_book(slug, 4, words=300)
    monkeypatch.setattr(review_chunks, "PART_WORDS", 1200)
    monkeypatch.setattr(review_batch, "POLL_SECONDS", 0)
    batch = FakeBatch(
        lambda custom_id, params: PART if "part" in custom_id else {"findings": [FINDING]}
    ).install()
    project = projects.get_project(slug)
    book = [(n, "", chapters.current_content(slug, n)) for n in range(1, 5)]
    findings = review_chunks.review(
        project, book, review_batch.waiting(lambda phase, done: None, lambda custom_id: True)
    )
    assert [f.chapters for f in findings] == [[1, 3]]
    assert [r["custom_id"] for r in batch.batches[0]] == [
        "book-review-part-1",
        "book-review-part-2",
    ]
    assert [r["custom_id"] for r in batch.batches[1]] == ["book-review"]
    assert review_batch._pending.load(slug, "_parts").batch_id == "batch-1"  # Until it is stored
