"""M21 slice 3: the beta reader chapter panel and the hand-over of findings to the M20 auto-fix."""

from app.autofix import ignore
from app.beta_readers import reading_store, store
from app.beta_readers.models import PersonaCreate, Reaction
from app.beta_readers.reading import digest
from app.chapters import store as chapters
from tests import test_chapters
from tests.test_autofix import CALL, LAMP, edit, review
from tests.test_autofix_queue import chapter
from tests.test_autofix_sources import by_source
from tests.test_autofix_verify import accept_fix, proposed
from tests.workflow import accept

book = test_chapters.book
claude = test_chapters.claude

FINGERPRINT = "beta:1:sie zündete die lampe an"


def finding(quote=LAMP, category="boring", severity="medium", explanation="Zieht sich."):
    return {"quote": quote, "category": category, "severity": severity, "explanation": explanation}


def reaction(persona_id, findings):
    return Reaction(
        persona_id=persona_id, engagement=4, would_continue="hesitant", impression="Ruhig.",
        continue_reason="Langsam", findings=findings,
    )  # fmt: skip


def read(client, slug, text_hash=None) -> tuple[int, int]:
    """Approved chapter 1 with stored reactions of two personas."""
    chapter(client, slug)
    assert accept(client, slug, 1).json()["status"] == "approved"
    anna = store.create_persona(slug, PersonaCreate(name="Anna")).id
    ben = store.create_persona(slug, PersonaCreate(name="Ben")).id
    bored = finding(severity="high", explanation="Langweilig.")
    reactions = [
        reaction(anna, [finding(), finding(CALL, "highlight", explanation="Schön.")]),
        reaction(ben, [bored, finding(CALL, "confusing")]),
    ]
    current = digest(chapters.current_content(slug, 1))
    reading_store.save_reactions(
        slug, 1, reactions, input_hash="h", text_hash=text_hash or current, job_id=1, model="m"
    )
    return anna, ben


def panel(client, slug):
    return client.get(f"/api/projects/{slug}/beta-readers/chapters/1").json()


def add(client, slug, fingerprints=None):
    body = {} if fingerprints is None else {"fingerprints": fingerprints}
    return client.post(f"/api/projects/{slug}/beta-readers/chapters/1/issues", json=body)


def test_chapter_panel_anchors_findings_and_marks_outdated_reactions(client, book, claude):
    read(client, book)
    data = panel(client, book)
    assert data["outdated"] is False
    assert [r["name"] for r in data["reactions"]] == ["Anna", "Ben"]
    assert "findings" not in data["reactions"][0]
    lamp = data["findings"][0]
    text = chapters.current_content(book, 1)
    assert text[lamp["offset"] : lamp["offset"] + lamp["length"]] == LAMP
    assert lamp["fingerprint"] == FINGERPRINT and lamp["issue_status"] is None


def test_changed_chapter_text_marks_the_run_outdated(client, book, claude):
    read(client, book, text_hash="older")
    data = panel(client, book)
    assert data["outdated"] is True
    assert all(r["outdated"] for r in data["reactions"])
    assert all(f["outdated"] for f in data["findings"])


def test_add_locate_propose_accept_and_verify(client, book, claude):
    read(client, book)
    fixer, _ = review(client, book, claude, [])
    result = add(client, book).json()
    # Highlights are not added; two readers on the same passage become one issue
    assert len(result["issue_ids"]) == 2 and result["skipped_dismissed"] == 0
    issues = by_source(client.get(f"/api/projects/{book}/chapters/issues").json(), "beta_reader")
    lamp = next(i for i in issues if i["fingerprint"] == FINGERPRINT)
    assert lamp["chapters"] == [1] and lamp["quote"] == LAMP
    assert lamp["severity"] == "high" and lamp["category"] == "boring"
    assert lamp["explanation"] == "Anna: Zieht sich.\nBen: Langweilig."
    assert panel(client, book)["findings"][0]["issue_status"] == "open"

    fix = proposed(client, book, fixer, lamp, [edit("p1", "Sie schaltete das Licht ein.")])
    assert fix["passages"][0]["text"] == LAMP
    assert "simulierten Testleser" in fixer.prompts[-1]
    accepted = accept_fix(client, book, fix)
    assert accepted["verification"]["resolved"] is True
    assert "Reaktion eines Testlesers" in fixer.verifies[-1]["prompt"]
    # Accepting in an approved chapter follows the M20 rule: it needs approval again
    status = client.get(f"/api/projects/{book}/chapters/1").json()["status"]
    assert status in ("review_pending", "auto_checked")
    assert panel(client, book)["findings"][0]["issue_status"] == "fixed"


def test_highlights_cannot_be_added(client, book, claude):
    read(client, book)
    response = add(client, book, ["beta:1:kommst du rief jonas brekke vom hafen in skarvik"])
    assert response.status_code == 200  # the same passage is also confusing for Ben
    only_highlight = add(client, book, ["beta:1:nothing"])
    assert only_highlight.status_code == 400
    assert only_highlight.json()["detail"]["code"] == "beta.no_findings"


def test_dismissed_finding_is_not_added_again(client, book, claude):
    read(client, book)
    issue_id = add(client, book, [FINGERPRINT]).json()["issue_ids"][0]
    client.post(f"/api/projects/{book}/chapters/issues/{issue_id}/dismiss")
    assert panel(client, book)["findings"][0]["issue_status"] == "dismissed"
    again = add(client, book, [FINGERPRINT]).json()
    assert again["issue_ids"] == [] and again["skipped_dismissed"] == 1
    # Dismissed reader findings stay out of the review's ignore list
    assert ignore.review_section(book, "de") == ""


def test_added_findings_survive_a_new_review(client, book, claude):
    read(client, book)
    ids = add(client, book).json()["issue_ids"]
    review(client, book, claude, [])
    issues = client.get(f"/api/projects/{book}/chapters/issues").json()
    assert sorted(i["id"] for i in by_source(issues, "beta_reader")) == sorted(ids)
