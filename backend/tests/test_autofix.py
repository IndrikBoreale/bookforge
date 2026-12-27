"""M20 slices 2a and 2b: located passage fixes for logic issues of the whole-book review."""

import pytest

from app.autofix import propose
from app.autofix.models import Passage
from app.errors import AppError
from tests.helpers.autofix import CALL, LAMP, NOWHERE, edit, finding, review
from tests.helpers.chapters import CHAPTER_ONE, draft
from tests.workflow import accept


def test_fix_across_chapters_is_proposed_and_accepted(client, book, claude):
    for number in (1, 2):
        client.post(f"/api/projects/{book}/chapters", json={"title": "T", "brief": "Abend"})
        draft(client, book, number)
        assert accept(client, book, number).json()["status"] == "approved"

    fixer, issues = review(client, book, claude, [finding([1, 2], quotes=[(2, CALL)])])
    issue = issues[0]
    assert issue["quotes"] == [{"chapter": 2, "quote": CALL}]
    assert issue["source"] == "review" and len(issue["fingerprint"]) == 16
    assert client.get(f"/api/projects/{book}/autofix/issues/{issue['id']}").json() is None

    fixer.edits = [
        edit("p1", "Sie schaltete das Licht ein."),
        edit("p2", "Mara winkte zurück.", op="insert_after"),
    ]
    url = f"/api/projects/{book}/autofix/issues/{issue['id']}/propose"
    fix = client.post(url, json={"instruction": "Kurz halten"}).json()
    assert fix["status"] == "ready"
    # Chapter 1: main quote; chapter 2: its own quote and the main quote
    assert [(p["id"], p["chapter"], p["text"]) for p in fix["passages"]] == [
        ("p1", 1, LAMP),
        ("p2", 2, CALL),
        ("p3", 2, LAMP),
    ]
    assert [e["passage_id"] for e in fix["edits"]] == ["p1", "p2"]
    assert fix["bases"] == {"1": 1, "2": 1}
    ops = [s["op"] for s in fix["previews"][0]["segments"]]
    assert "delete" in ops and "insert" in ops
    prompt = fixer.prompts[-1]
    assert '<passage id="p2">' in prompt and "Kurz halten" in prompt
    assert "Mara Lindqvist" in prompt  # Mentioned Story Bible entry

    # The author edits one replacement before accepting
    accepted = client.post(
        f"/api/projects/{book}/autofix/fixes/{fix['id']}/accept",
        json={"replacements": {"p2": "Mara hob die Hand."}},
    ).json()
    assert accepted["status"] == "accepted"
    assert accepted["edits"][1]["replacement"] == "Mara hob die Hand."

    one = client.get(f"/api/projects/{book}/chapters/1").json()
    assert "Sie schaltete das Licht ein." in one["content"] and LAMP not in one["content"]
    assert one["versions"][0]["kind"] == "fix"
    assert one["status"] == "auto_checked"  # Approval lost, automatic check already done
    two = client.get(f"/api/projects/{book}/chapters/2").json()
    assert f"{CALL}\n\nMara hob die Hand." in two["content"]
    assert LAMP in two["content"]  # p3 had no edit
    assert client.get(f"/api/projects/{book}/chapters/issues").json()[0]["status"] == "fixed"

    again = client.post(f"/api/projects/{book}/autofix/fixes/{fix['id']}/accept", json={})
    assert again.json()["detail"]["code"] == "autofix.not_pending"


PASSAGES = [Passage(id=f"p{n}", chapter=n, start=0, end=1, text="x") for n in (1, 2, 10)]


@pytest.mark.parametrize(
    ("named", "meant"),
    [
        *(("p1", "p1"), ("P1", "p1"), ("p1 ", "p1"), ("Passage p1", "p1"), ("1", "p1")),
        *(("passage 2", "p2"), ('id="p2"', "p2"), ("<p10>", "p10"), ("[P 2]", "p2"), ("p01", "p1")),
        *(("p9", None), ("9", None), ("", None), ("p", None), (None, None), (1, None)),
        # Two numbers, or one that may count something else
        *(("p1, p2", None), ("p1-p2", None), ("p1.5", None), ("Kapitel 1", None), ("p12", None)),
    ],
)
def test_a_passage_id_is_understood_or_the_answer_is_invalid(named, meant):
    answer = {"edits": [edit("p1", "a"), edit(named, "b")], "question": ""}
    if meant is None:
        with pytest.raises(AppError, match="llm.invalid_json"):
            propose.known_passages(answer, PASSAGES)
        return
    read = propose.known_passages(answer, PASSAGES)
    assert [e["passage_id"] for e in read["edits"]] == ["p1", meant]
    assert read["question"] == "" and answer["edits"][1]["passage_id"] == named


def test_an_edit_of_an_unknown_passage_makes_the_answer_invalid(client, book, claude):
    """The API schema used to rule it out. The edits belong together, so no part is kept."""
    client.post(f"/api/projects/{book}/chapters", json={"title": "T", "brief": "Abend"})
    draft(client, book, 1)
    fixer, issues = review(client, book, claude, [finding([1])])
    url = f"/api/projects/{book}/autofix/issues/{issues[0]['id']}"
    fixer.edits = [edit("p1", "Sie schaltete das Licht ein."), edit("p9", "Mara wartete.")]
    answer = client.post(f"{url}/propose", json={})
    assert answer.status_code == 502
    assert answer.json()["detail"]["code"] == "llm.invalid_json"
    assert client.get(url).json() is None  # nothing stored

    fixer.edits = [edit("Passage P1", "Sie schaltete das Licht ein.")]
    fix = client.post(f"{url}/propose", json={}).json()
    assert [e["passage_id"] for e in fix["edits"]] == ["p1"]


def test_unlocated_stale_and_rejected_fixes(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "T", "brief": "Abend"})
    draft(client, book, 1)
    # Nothing in the explanation matches a name or a word of the chapter
    nothing = finding([1], quote=NOWHERE, explanation="Widerspruch zur Zeitlinie.")
    fixer, issues = review(client, book, claude, [finding([1]), nothing])
    located, lost = issues
    base = f"/api/projects/{book}/autofix"

    missing = client.post(f"{base}/issues/{lost['id']}/propose", json={})
    assert missing.json()["detail"]["code"] == "autofix.not_located"
    assert fixer.locates == []  # No candidate paragraph: Haiku is not asked

    # A question for the author; the edits can still be accepted
    fixer.edits, fixer.question = [edit("p1", "Sie schaltete das Licht ein.")], "Gas oder Strom?"
    asked = client.post(f"{base}/issues/{located['id']}/propose", json={}).json()
    assert asked["status"] == "needs_author" and asked["question"] == "Gas oder Strom?"

    # Rejecting keeps the issue open; proposing again replaces nothing that was decided
    fixer.question = ""
    rejected = client.post(f"{base}/fixes/{asked['id']}/reject").json()
    assert rejected["status"] == "rejected"
    assert client.get(f"/api/projects/{book}/chapters/issues").json()[0]["status"] == "open"

    # The chapter moved on elsewhere: the passage is found again
    fix = client.post(f"{base}/issues/{located['id']}/propose", json={}).json()
    moved = "Ein neuer erster Absatz.\n\n" + CHAPTER_ONE
    client.put(f"/api/projects/{book}/chapters/1/content", json={"content": moved})
    ok = client.post(f"{base}/fixes/{fix['id']}/accept", json={})
    assert ok.status_code == 200, ok.text
    content = client.get(f"/api/projects/{book}/chapters/1").json()["content"]
    assert content.startswith("Ein neuer erster Absatz.") and "schaltete" in content

    # The passage itself was edited away: the proposal becomes stale, nothing changes
    fixer, issues = review(
        client, book, claude, [finding([1], quote="Sie schaltete das Licht ein.")]
    )
    fixer.edits = [edit("p1", "Sie wartete.")]
    issue = next(i for i in issues if i["status"] == "open")
    fix = client.post(f"{base}/issues/{issue['id']}/propose", json={}).json()
    assert "id" in fix, fix
    client.put(
        f"/api/projects/{book}/chapters/1/content",
        json={"content": content.replace("schaltete das Licht ein", "wartete")},
    )
    stale = client.post(f"{base}/fixes/{fix['id']}/accept", json={})
    assert stale.json()["detail"]["code"] == "autofix.stale"
    assert client.get(f"{base}/issues/{issue['id']}").json()["status"] == "stale"


def test_translation_projects_are_excluded(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "T", "brief": "Abend"})
    draft(client, book, 1)
    _, issues = review(client, book, claude, [finding([1])])
    from app.projects import store as projects

    project = projects.get_project(book)
    projects.replace_project(project.model_copy(update={"translation_of": "original"}))
    response = client.post(
        f"/api/projects/{book}/autofix/issues/{issues[0]['id']}/propose", json={}
    )
    assert response.json()["detail"]["code"] == "autofix.translation"


def located(client, book, claude, explanation, picks=()):
    """Propose a fix for a finding whose quote does not anchor; the located passage texts."""
    fixer, issues = review(client, book, claude, [finding([1], NOWHERE, explanation=explanation)])
    fixer.picks, fixer.edits = list(picks), [edit("p1", "Neu.")]
    response = client.post(
        f"/api/projects/{book}/autofix/issues/{issues[-1]['id']}/propose", json={}
    )
    body = response.json()
    texts = [p["text"] for p in body["passages"]] if response.status_code == 200 else body
    return fixer, texts


def test_fallback_to_story_bible_names(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "T", "brief": "Abend"})
    draft(client, book, 1)
    client.post(
        f"/api/projects/{book}/bible",
        json={"type": "object", "name": "Sturmlaterne", "aliases": ["Lampe"]},
    )
    # The alias names exactly one paragraph: no embeddings ranking, no Haiku
    fixer, texts = located(client, book, claude, "Die Lampe ist elektrisch.")
    assert texts == [LAMP] and fixer.locates == []
    # The alias "Mara" of the Story Bible entry Mara Lindqvist
    fixer, texts = located(client, book, claude, "Mara kann nicht dort sein.")
    assert texts == ["Mara Lindqvist stieg zum Leuchtturm hinauf."]


def test_fallback_to_embeddings_and_haiku(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "T", "brief": "Abend"})
    draft(client, book, 1)
    # One paragraph clearly closest to the explanation
    fixer, texts = located(client, book, claude, "Der Leuchtturm hat keine Treppe hinauf.")
    assert texts == ["Mara Lindqvist stieg zum Leuchtturm hinauf."] and fixer.locates == []

    # Two paragraphs about equally close: Haiku picks among numbered excerpts
    fixer, texts = located(client, book, claude, "Lampe und Leuchtturm passen nicht.", [2, 7])
    assert texts == [LAMP]  # Out-of-range numbers are dropped
    call = fixer.locates[0]
    assert call["model"] == "claude-haiku-5-5" and call["effort"] == "low"
    assert "[1] Mara Lindqvist stieg" in call["prompt"] and f"[2] {LAMP}" in call["prompt"]
    assert "* * *" not in call["prompt"]  # Scene breaks are no candidates

    # Haiku finds nothing: the finding cannot be located
    _, body = located(client, book, claude, "Lampe und Leuchtturm passen nicht.")
    assert body["detail"]["code"] == "autofix.not_located"


def test_haiku_alone_without_embeddings(client, book, claude):
    from app.style import passages

    client.post(f"/api/projects/{book}/chapters", json={"title": "T", "brief": "Abend"})
    draft(client, book, 1)

    def offline(texts):
        raise OSError("model not downloaded")

    passages.set_embedder(offline)
    fixer, texts = located(client, book, claude, "Der Leuchtturm hat keine Treppe.", [3])
    assert texts == [LAMP]
    assert "[3] Sie zündete" in fixer.locates[0]["prompt"]
