"""A chapter is deleted, or its finding changes, while Claude works on a fix (#401): no proposal
is stored for text that is gone. Also which main quote a finding keeps after a deletion."""

import json

import pytest

from app.book.review import Finding
from app.chapters import issues
from app.chapters import store as chapters
from tests.helpers.autofix import edit, finding
from tests.helpers.llm import FakeBatch, FakeLLM
from tests.helpers.variants import add_rows, rows

TEXTS = {
    1: "Mara zündete die Lampe an.",
    2: "Der Regen hörte endlich auf.",
    3: "Jonas flickte schweigend das alte Netz.",
    4: "Niemand öffnete die rote Tür.",
    5: "Im Keller brannte kein Licht mehr.",
}
FIX = {"edits": [edit("p1", "Neuer Satz.")], "needs_author": False, "question": ""}


@pytest.fixture
def novel(client, project) -> str:
    for number in TEXTS:
        _write(client, project["slug"], number)
    return project["slug"]


def _write(client, slug: str, number: int) -> None:
    created = client.post(f"/api/projects/{slug}/chapters", json={"title": f"Teil {number}"})
    assert created.status_code == 201
    chapters.add_version(slug, number, TEXTS[number], "generated")


def _delete(client, slug: str, *, again: bool = True) -> None:
    """The last chapter; `again`: a new one with the same text takes its number."""
    assert client.delete(f"/api/projects/{slug}/chapters/5").status_code == 204
    if again:
        _write(client, slug, 5)


def _finding(slug: str, numbers: list[int], quote: str = "", **values) -> int:
    quotes = [{"chapter": n, "quote": TEXTS[n]} for n in numbers]
    row = {
        "chapters": json.dumps(numbers),
        "category": "contradiction",
        "severity": "high",
        "quote": quote or TEXTS[numbers[-1]],
        "quotes": json.dumps(quotes),
        "source": "review",
        "status": "open",
        **values,
    }
    return add_rows(slug, "chapter_issues", row)[0]


def _stored(slug: str) -> list[tuple]:
    return rows(slug, "SELECT issue_id, status FROM issue_fixes ORDER BY issue_id")


class Meanwhile(FakeBatch):
    """`action` happens while the poll waits for the API: after the job was read."""

    action = staticmethod(lambda: None)

    def poll(self, batch_id: str) -> dict:
        action, self.action = self.action, lambda: None
        action()
        return super().poll(batch_id)


def _batch(client, slug: str, **values) -> Meanwhile:
    batch = Meanwhile(lambda custom_id, params: FIX, **values).install()
    result = client.post(f"/api/projects/{slug}/autofix/propose-all").json()
    assert result["mode"] == "batch" and result["failed"] == {}
    return batch


def _job(client, slug: str) -> dict:
    return client.get(f"/api/projects/{slug}/autofix/job").json()


@pytest.mark.parametrize("again", [True, False], ids=["written-again", "deleted"])
def test_a_deletion_between_reading_the_job_and_storing(client, novel, again):
    ids = [_finding(novel, n) for n in ([5], [1, 3, 5], [1], [2], [3], [4])]
    batch = _batch(client, novel)
    batch.action = lambda: _delete(client, novel, again=again)

    job = _job(client, novel)
    assert (job["status"], job["errors"]) == ("ended", {})
    skipped = ids[:2]
    assert job["states"] == {str(i): "skipped" if i in skipped else "done" for i in ids}
    assert _stored(novel) == [(i, "ready") for i in ids[2:]]


def test_a_deletion_during_a_poll_that_is_too_early(client, novel):
    """That poll must not write the states it has read before."""
    ids = [_finding(novel, n) for n in ([1], [2], [3], [4], [1, 3, 5])]
    batch = _batch(client, novel, status="in_progress")
    batch.action = lambda: _delete(client, novel)
    states = {str(i): "pending" for i in ids[:4]} | {str(ids[4]): "skipped"}
    assert _job(client, novel)["states"] == states

    batch.status = "ended"
    assert _job(client, novel)["states"] == states | {str(i): "done" for i in ids[:4]}
    assert _stored(novel) == [(i, "ready") for i in ids[:4]]


def test_a_finding_that_no_longer_names_the_chapter_is_skipped(client, novel):
    """A later review can give an open thread other chapters; it keeps its id."""
    ids = [_finding(novel, n) for n in ([1], [2], [3], [4], [2, 5])]
    batch = _batch(client, novel)
    batch.action = lambda: issues._issues.update(novel, ids[4], {"chapters": [2]})
    assert _job(client, novel)["states"][str(ids[4])] == "skipped"
    assert _stored(novel) == [(i, "ready") for i in ids[:4]]


def test_a_poll_that_was_cut_off_goes_on_where_it_stopped(client, novel, monkeypatch):
    from app.autofix import queue

    ids = [_finding(novel, [n]) for n in TEXTS]
    _batch(client, novel)
    store_result, calls = queue.store_result, []

    def cut_off(*args):
        calls.append(args)
        if len(calls) == 3:
            raise KeyboardInterrupt
        return store_result(*args)

    with monkeypatch.context() as patch:
        patch.setattr(queue, "store_result", cut_off)
        with pytest.raises(KeyboardInterrupt):
            queue.poll(novel)
    assert _stored(novel) == [(i, "ready") for i in ids[:2]]
    assert _job(client, novel)["states"] == {str(i): "done" for i in ids}
    assert _stored(novel) == [(i, "ready") for i in ids]


@pytest.mark.parametrize(
    ("numbers", "status", "code"),
    [([1, 3, 5], 409, "issue.other_chapter"), ([5], 404, "issue.not_found")],
)
def test_a_single_proposal_for_a_chapter_deleted_meanwhile(client, novel, numbers, status, code):
    issue_id = _finding(novel, numbers)

    def reply(call):
        _delete(client, novel)
        return FIX

    FakeLLM({"needs_author": reply}, strict=True).install()
    refused = client.post(f"/api/projects/{novel}/autofix/issues/{issue_id}/propose", json={})
    assert (refused.status_code, refused.json()["detail"]["code"]) == (status, code)
    assert _stored(novel) == []


def test_a_finding_dismissed_meanwhile_gets_no_proposal(client, novel):
    issue_id = _finding(novel, [1])

    def reply(call):
        issues.set_status(novel, issue_id, "dismissed")
        return FIX

    FakeLLM({"needs_author": reply}, strict=True).install()
    refused = client.post(f"/api/projects/{novel}/autofix/issues/{issue_id}/propose", json={})
    assert refused.json()["detail"]["code"] == "issue.not_open"
    assert _stored(novel) == []


# --- The main quote -----------------------------------------------------------------------


@pytest.mark.parametrize("status", ["open", "dismissed"])
@pytest.mark.parametrize(
    ("quote", "kept"),
    [
        (TEXTS[5], ""),
        (TEXTS[3], TEXTS[3]),
        # As auto-fix finds it: other quotation marks and spacing do not matter
        (
            "„Jonas  flickte schweigend das alte Netz.“",
            "„Jonas  flickte schweigend das alte Netz.“",
        ),
        (TEXTS[2], ""),  # Only in a chapter the finding does not name
    ],
    ids=["deleted-chapter", "remaining-chapter", "other-typography", "not-involved"],
)
def test_a_main_quote_that_no_remaining_chapter_contains_goes(client, novel, status, quote, kept):
    issue_id = _finding(novel, [1, 3, 5], quote, status=status)
    _delete(client, novel)
    issue = issues.get_issue(novel, issue_id)
    assert (issue.quote, issue.chapters) == (kept, [1, 3])
    assert [q.chapter for q in issue.quotes] == [1, 3]


def test_a_quote_the_fix_replaced_stays_as_history(client, novel):
    """No chapter contains it any more, whichever it came from."""
    issue_id = _finding(
        novel, [1, 3, 5], "Mara löschte die Lampe.", status="fixed", fixed_chapter=1
    )
    _delete(client, novel)
    assert issues.get_issue(novel, issue_id).quote == "Mara löschte die Lampe."


def test_a_repeated_phrase_stays(client, novel):
    """It is the finding itself, counted word by word without punctuation."""
    chapters.add_version(novel, 1, "Sie kam, sah und siegte. Er kam, sah und siegte.", "edited")
    phrase = {"source": "repetition", "category": "repetition"}
    issue_id = _finding(novel, [1, 5], "kam sah und siegte", **phrase)
    _delete(client, novel)
    assert issues.get_issue(novel, issue_id).quote == "kam sah und siegte"


@pytest.mark.parametrize(("quote", "hidden"), [(TEXTS[5], False), ("", True)])
def test_a_dropped_quote_does_not_hide_other_findings_later(client, novel, quote, hidden):
    """After a second deletion a dismissed finding must not look like one without a quote,
    unless it was reported that way."""
    numbers = [1, 2, 4, 5]
    reported = issues.fingerprint("contradiction", numbers, quote)
    values = {"status": "dismissed", "fingerprint": reported}
    issue_id = _finding(novel, numbers, **values)
    issues._issues.update(novel, issue_id, {"quote": quote})
    _delete(client, novel, again=False)
    assert client.delete(f"/api/projects/{novel}/chapters/4").status_code == 204

    other = Finding.model_validate(finding([1, 2], ""))
    assert issues.replace_from_review(novel, [other], {1, 2, 3}) == (0 if hidden else 1)
    assert [i.id for i in issues.dismissed_findings(novel)] == [issue_id]
