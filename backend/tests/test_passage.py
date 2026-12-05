"""M16: version diff, passage rewrite and how passage rewrites feed learning."""

import pytest

from app.chapters import history
from app.chapters import store as chapters
from app.chapters.diff import _chunks, diff_texts
from app.chapters.models import ChapterCreate
from app.learning import service
from app.llm import client as llm
from app.llm.blocks import system_text
from tests.helpers.chapters import CHAPTER_ONE, FakeClaude, draft, sse
from tests.workflow import accept


def rebuild(segments, side):
    keep = {"from": {"equal", "delete"}, "to": {"equal", "insert"}}[side]
    return "".join(s.text for s in segments if s.op in keep)


# --- Diff ---------------------------------------------------------------------------


def test_diff_is_word_level_within_sentences():
    a = "Mara stieg hinauf. Der Wind war kalt und nass.\n\nSie zündete die Lampe an."
    b = "Mara stieg hinauf. Der Wind war eisig und nass.\n\nSie zündete die alte Lampe an."
    segments = diff_texts(a, b)
    assert rebuild(segments, "from") == a
    assert rebuild(segments, "to") == b
    changes = [(s.op, s.text) for s in segments if s.op != "equal"]
    assert changes == [("delete", "kalt"), ("insert", "eisig"), ("insert", "alte ")]


def test_diff_merges_neighbouring_word_changes():
    segments = diff_texts("Das alte rote Haus stand still.", "Das neue blaue Haus stand still.")
    changes = [(s.op, s.text) for s in segments if s.op != "equal"]
    assert changes == [("delete", "alte rote"), ("insert", "neue blaue")]


def test_diff_shows_rewritten_sentence_as_a_whole():
    a = "Er lachte laut über den Witz. Dann ging er."
    b = "Niemand im Raum verstand, warum sie schwieg. Dann ging er."
    segments = diff_texts(a, b)
    assert segments[0].op == "delete" and segments[0].text.startswith("Er lachte laut")
    assert segments[1].op == "insert" and segments[1].text.startswith("Niemand im Raum")
    assert rebuild(segments, "from") == a and rebuild(segments, "to") == b


def test_diff_identical_and_empty():
    assert [s.op for s in diff_texts("Gleich. Gleich.", "Gleich. Gleich.")] == ["equal"]
    assert [s.op for s in diff_texts("", "Neu.")] == ["insert"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a.  \n b", ["a.  ", "\n ", "b"]),
        ("x\t\t\ny", ["x\t\t\n", "y"]),
        ("  \n start", ["  \n ", "start"]),
        ("Eins. Zwei!\n\nDrei", ["Eins. ", "Zwei!\n\n", "Drei"]),
    ],
)
def test_diff_chunks_split_at_sentences_and_line_breaks(text, expected):
    assert _chunks(text) == expected


def test_diff_chunks_long_whitespace_run_is_linear():
    # A long run of tabs without a line break used to be scanned once per position
    text = "a" + "\t" * 50_000 + "b"
    assert _chunks(text) == [text]


# --- Fixtures -------------------------------------------------------------------------


class PassageClaude(FakeClaude):
    def __init__(self):
        super().__init__()
        self.passage_text = "Sie entzündete das Feuer im Glas."

    def stream(self, **kwargs):
        if "<passage>" in kwargs["prompt"]:
            self.stream_calls.append(kwargs)
            yield from (self.passage_text[:10], self.passage_text[10:])
            return
        yield from super().stream(**kwargs)


@pytest.fixture
def claude():
    fake = PassageClaude()
    llm.set_llm(fake)
    llm.set_stream_llm(fake.stream)
    return fake


@pytest.fixture
def chapter(client, project, claude):
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    draft(client, slug, 1)
    return slug


def select(text, passage):
    start = text.index(passage)
    return start, start + len(passage)


# --- Passage rewrite --------------------------------------------------------------------


def test_passage_rewrite_streams_and_stores_nothing(client, chapter, claude):
    start, end = select(CHAPTER_ONE, "Sie zündete die Lampe an.")
    response = client.post(
        f"/api/projects/{chapter}/chapters/1/passage",
        json={"content": CHAPTER_ONE, "start": start, "end": end, "instruction": "Bildhafter"},
    )
    events = sse(response)
    assert [e["type"] for e in events] == ["text", "text", "done"]
    assert events[-1]["text"] == claude.passage_text

    call = claude.stream_calls[-1]
    assert "Story Bible" in system_text(call["system"])  # same system as the pipeline
    prompt = call["prompt"]
    assert "<passage>\nSie zündete die Lampe an.\n</passage>" in prompt
    assert "Kapiteltext vor der Passage" in prompt and "„Kommst du?“" in prompt
    assert "Die Passage steht am Ende des Kapitels." in prompt
    assert "Bildhafter" in prompt

    versions = client.get(f"/api/projects/{chapter}/chapters/1").json()["versions"]
    assert len(versions) == 1


def test_passage_rejects_invalid_ranges(client, chapter):
    url = f"/api/projects/{chapter}/chapters/1/passage"
    bad = sse(client.post(url, json={"content": "Text.", "start": 3, "end": 2}))
    assert bad == [{"type": "error", "code": "passage.invalid_range", "params": {}}]
    blank = sse(client.post(url, json={"content": "A    B.", "start": 1, "end": 4}))
    assert blank[0]["code"] == "passage.empty"


def test_accept_stores_unsaved_edits_and_passage_separately(client, chapter):
    # The author edited the text in the editor without saving, then rewrote a passage
    edited = CHAPTER_ONE.replace("stieg zum", "stieg langsam zum")
    start, end = select(edited, "Sie zündete die Lampe an.")
    detail = client.post(
        f"/api/projects/{chapter}/chapters/1/passage/accept",
        json={
            "content": edited,
            "start": start,
            "end": end,
            "instruction": "Bildhafter",
            "replacement": "  Sie entzündete das Feuer im Glas.\n",
        },
    ).json()
    assert [v["kind"] for v in detail["versions"]] == ["passage", "edited", "generated"]
    assert detail["versions"][0]["feedback"] == "Bildhafter"
    assert detail["content"] == edited.replace(
        "Sie zündete die Lampe an.", "Sie entzündete das Feuer im Glas."
    )

    # Default diff: latest Claude version that differs from the current text
    result = client.post(f"/api/projects/{chapter}/chapters/1/diff", json={}).json()
    assert result["from_version"] == 1 and result["to_version"] == 3
    assert result["added_words"] > 0 and result["removed_words"] > 0
    # Explicit versions and free text
    result = client.post(
        f"/api/projects/{chapter}/chapters/1/diff",
        json={"from_version": 2, "to_text": detail["content"] + " Ende."},
    ).json()
    inserted = [s["text"] for s in result["segments"] if s["op"] == "insert"]
    assert "Ende." in "".join(inserted)
    assert result["to_version"] is None


def test_accept_validates_selection(client, chapter):
    response = client.post(
        f"/api/projects/{chapter}/chapters/1/passage/accept",
        json={"content": CHAPTER_ONE, "start": 0, "end": 999, "replacement": "X"},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "passage.invalid_range"


def test_passage_rewrite_blocked_when_approved(client, chapter):
    accept(client, chapter, 1)
    events = sse(
        client.post(
            f"/api/projects/{chapter}/chapters/1/passage",
            json={"content": CHAPTER_ONE, "start": 0, "end": 5},
        )
    )
    assert events[0]["code"] == "chapter.locked"


# --- Learning attribution ----------------------------------------------------------------

AI = "Eins ist hier. Zwei ist da. Drei ist dort. Vier ist weg."


def test_author_segments_skip_claude_passage_changes(project):
    slug = project["slug"]
    chapters.create_chapter(slug, ChapterCreate())
    chapters.add_version(slug, 1, AI, "generated")
    author1 = AI.replace("Eins ist hier.", "Eins steht hier.")
    chapters.add_version(slug, 1, author1, "edited")
    passage = author1.replace("Drei ist dort.", "Drei wartet geduldig dort drüben.")
    chapters.add_version(slug, 1, passage, "passage", "länger")
    author2 = passage.replace("Vier ist weg.", "Vier fehlt.")
    chapters.add_version(slug, 1, author2, "edited")

    assert history.author_segments(slug, 1) == [(AI, author1), (passage, author2)]
    pairs, feedback = service._learning_material(slug, 1)
    assert pairs == [("Eins ist hier.", "Eins steht hier."), ("Vier ist weg.", "Vier fehlt.")]
    assert feedback == ["länger"]  # the author's instruction is still a signal


def test_only_passage_rewrite_teaches_nothing(project):
    slug = project["slug"]
    chapters.create_chapter(slug, ChapterCreate())
    chapters.add_version(slug, 1, AI, "generated")
    chapters.add_version(slug, 1, AI.replace("Zwei ist da.", "Zwei liegt da."), "passage")
    assert history.author_segments(slug, 1) == []
    assert service._learning_material(slug, 1) == ([], [])


def test_full_redraft_resets_history(project):
    slug = project["slug"]
    chapters.create_chapter(slug, ChapterCreate())
    chapters.add_version(slug, 1, AI, "generated")
    chapters.add_version(slug, 1, AI.replace("Eins", "Null"), "edited")
    chapters.add_version(slug, 1, "Ganz neu. Wirklich.", "regenerated", "neu")
    chapters.add_version(slug, 1, "Ganz neu. Wirklich wahr.", "edited")
    assert history.author_segments(slug, 1) == [("Ganz neu. Wirklich.", "Ganz neu. Wirklich wahr.")]


# --- M26: variants side by side ---------------------------------------------------------


class VariantClaude(PassageClaude):
    def stream(self, **kwargs):
        prompt = kwargs["prompt"]
        if "Variante" in prompt:
            self.stream_calls.append(kwargs)
            n = prompt.split("Du schreibst Variante ")[1][0]
            yield from (f"Variante {n}: ", "das Licht brennt.")
            return
        yield from super().stream(**kwargs)


def test_passage_variants_stream_in_parallel(client, chapter, claude):
    fake = VariantClaude()
    llm.set_stream_llm(fake.stream)
    start, end = select(CHAPTER_ONE, "Sie zündete die Lampe an.")
    response = client.post(
        f"/api/projects/{chapter}/chapters/1/passage",
        json={"content": CHAPTER_ONE, "start": start, "end": end, "variants": 3},
    )
    events = sse(response)
    texts = [e for e in events if e["type"] == "text"]
    assert sorted({e["variant"] for e in texts}) == [0, 1, 2]
    done = events[-1]
    assert done["type"] == "done"
    assert sorted(done["variants"]) == [f"Variante {n}: das Licht brennt." for n in (1, 2, 3)]
    assert done["text"] == done["variants"][0]
    approaches = {
        c["prompt"].split("Ansatz dieser Variante:")[1].strip() for c in fake.stream_calls
    }
    assert len(approaches) == 3  # every variant gets its own approach
    # Nothing is stored; one variant is accepted like a single rewrite
    accepted = client.post(
        f"/api/projects/{chapter}/chapters/1/passage/accept",
        json={
            "content": CHAPTER_ONE,
            "start": start,
            "end": end,
            "replacement": done["variants"][1],
        },
    )
    assert done["variants"][1] in accepted.json()["content"]


def test_single_variant_prompt_unchanged(client, chapter, claude):
    start, end = select(CHAPTER_ONE, "Sie zündete die Lampe an.")
    client.post(
        f"/api/projects/{chapter}/chapters/1/passage",
        json={"content": CHAPTER_ONE, "start": start, "end": end, "variants": 1},
    )
    assert "Variante" not in claude.stream_calls[-1]["prompt"]


def test_at_most_three_variants(client, chapter):
    response = client.post(
        f"/api/projects/{chapter}/chapters/1/passage",
        json={"content": CHAPTER_ONE, "start": 0, "end": 5, "variants": 4},
    )
    assert response.status_code == 422
