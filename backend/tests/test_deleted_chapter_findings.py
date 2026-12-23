"""Findings and fix proposals after the last chapter of a project was deleted (#390): what
only concerned that chapter is gone, the rest stays without it, and nothing old shows up at,
or hides a new finding about, a chapter written again under the same number."""

import json

import pytest

from app.chapters import issues
from app.chapters import store as chapters
from app.prompts import load_prompts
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
REVIEW = ("review", "verify")
WAITING = ("ready", "needs_author", "stale")
IGNORED = load_prompts("autofix")["de"]["ignored_title"]
FIX = {"edits": [edit("p1", "Neuer Satz.")], "needs_author": False, "question": ""}


@pytest.fixture
def novel(client, project) -> str:
    """The slug of a project with five written chapters."""
    return _written(client, project["slug"], 5)


@pytest.fixture
def short(client, project) -> str:
    """Three chapters, for the tests in which the numbers do not matter."""
    return _written(client, project["slug"], 3)


def _written(client, slug: str, last: int) -> str:
    for number in range(1, last + 1):
        _write(client, slug, number)
    return slug


def _write(client, slug: str, number: int, more: str = "") -> None:
    created = client.post(f"/api/projects/{slug}/chapters", json={"title": f"Teil {number}"})
    assert created.status_code == 201
    chapters.add_version(slug, number, TEXTS[number] + more, "generated")


def _delete(client, slug: str, number: int) -> None:
    assert client.delete(f"/api/projects/{slug}/chapters/{number}").status_code == 204


def _stored(slug: str, numbers: list[int], source: str = "review", status: str = "open") -> int:
    """A finding with one quote per chapter and one proposal of every status, each of which
    changes the last chapter named."""
    closed = {} if status == "open" else {"resolved_at": "2026-01-02"}
    if status == "fixed":
        closed["fixed_chapter"] = max(numbers)
    issue_id = add_rows(
        slug,
        "chapter_issues",
        {
            "chapters": json.dumps(numbers),
            "category": "contradiction",
            "severity": "high",
            "quote": TEXTS[1],
            "quotes": json.dumps([{"chapter": n, "quote": TEXTS[n]} for n in numbers]),
            "source": source,
            "fingerprint": issues.fingerprint("contradiction", numbers, TEXTS[1]),
            "status": status,
            **closed,
        },
    )[0]
    _add_fixes(slug, issue_id, max(numbers))
    return issue_id


def _add_fixes(slug: str, issue_id: int, number: int) -> None:
    text = TEXTS[number]
    passage = {"id": "p1", "chapter": number, "start": 0, "end": len(text), "text": text}
    proposal = {
        "issue_id": issue_id,
        "passages": json.dumps([passage]),
        "edits": json.dumps(FIX["edits"]),
        "bases": json.dumps({number: 1}),
    }
    statuses = ("accepted", "rejected", *WAITING)
    add_rows(slug, "issue_fixes", *({**proposal, "status": s} for s in statuses))


def _fixes(slug: str, issue_id: int) -> list[str]:
    found = rows(slug, "SELECT status FROM issue_fixes WHERE issue_id = ? ORDER BY id", issue_id)
    return [status for (status,) in found]


def _issue(slug: str, issue_id: int):
    return next((i for i in issues.list_issues(slug) if i.id == issue_id), None)


def _review(client, slug: str, *found: dict) -> str:
    """Runs the whole-book review with these findings; returns its prompt."""
    llm = FakeLLM({"findings": {"findings": list(found)}}).install()
    assert client.post(f"/api/projects/{slug}/book/review", json={}).status_code == 200
    return llm.calls_for("findings")[-1]["prompt"]


def _open(slug: str) -> list[list[int]]:
    """The chapters of every open finding of the review."""
    return [i.chapters for i in issues.list_issues(slug, "open") if i.source in REVIEW]


def _dismiss(client, slug: str, issue_id: int) -> None:
    url = f"/api/projects/{slug}/chapters/issues/{issue_id}/dismiss"
    assert client.post(url).status_code == 200


# --- What is deleted and what stays --------------------------------------------------------


@pytest.mark.parametrize("source", ["review", "thread"])
def test_a_finding_about_the_deleted_chapter_only_goes(client, short, source):
    ids = [_stored(short, [3], source, status) for status in ("open", "fixed", "dismissed")]
    _delete(client, short, 3)
    assert [(_issue(short, i), _fixes(short, i)) for i in ids] == [(None, [])] * 3


@pytest.mark.parametrize("source", REVIEW)
def test_an_open_contradiction_without_its_other_side_goes(client, short, source):
    issue_id = _stored(short, [1, 3], source)
    _delete(client, short, 3)
    assert _issue(short, issue_id) is None and _fixes(short, issue_id) == []


def test_an_open_finding_of_another_source_stays_for_one_chapter(client, short):
    issue_id = _stored(short, [1, 3], "thread")
    _delete(client, short, 3)
    issue = _issue(short, issue_id)
    assert (issue.status, issue.chapters) == ("open", [1])
    assert _fixes(short, issue_id) == ["accepted", "rejected"]


@pytest.mark.parametrize("source", ["review", "thread"])
def test_an_open_finding_about_more_chapters_stays_for_them(client, novel, source):
    issue_id = _stored(novel, [1, 3, 5], source)
    _delete(client, novel, 5)
    issue = _issue(novel, issue_id)
    assert (issue.status, issue.chapters) == ("open", [1, 3])
    assert [q.chapter for q in issue.quotes] == [1, 3]
    assert _fixes(novel, issue_id) == ["accepted", "rejected"]


@pytest.mark.parametrize("numbers", [[1, 5], [1, 3, 5]])
@pytest.mark.parametrize("status", ["fixed", "dismissed"])
def test_a_closed_finding_stays_as_history(client, novel, status, numbers):
    issue_id = _stored(novel, numbers, status=status)
    before = _issue(novel, issue_id)
    _delete(client, novel, 5)
    issue = _issue(novel, issue_id)
    assert (issue.status, issue.chapters) == (status, numbers[:-1])
    assert issue.fixed_chapter is None
    assert (issue.quote, issue.resolved_at) == (before.quote, before.resolved_at)
    assert _fixes(novel, issue_id) == ["accepted", "rejected"]


def test_a_finding_fixed_in_another_chapter_still_waits_for_its_approval(client, short):
    issue_id = _stored(short, [1, 3], status="fixed")
    issues.set_status(short, issue_id, "fixed", fixed_chapter=1)
    _delete(client, short, 3)
    assert [i.id for i in issues.awaiting_approval(short, set())] == [issue_id]


@pytest.mark.parametrize("status", ["fixed", "dismissed"])
def test_a_waiting_proposal_of_a_closed_finding_cannot_be_accepted_later(client, short, status):
    """Opening the finding again must not bring back an edit of the deleted text, even if
    the new chapter contains the same passage."""
    issue_id = _stored(short, [1, 3], status=status)
    sql = "SELECT id FROM issue_fixes WHERE status = 'ready'"
    fix_id = rows(short, sql)[0][0]
    _delete(client, short, 3)
    _write(client, short, 3, more="\n\nEin neuer Absatz.")
    url = f"/api/projects/{short}"
    assert client.post(f"{url}/chapters/issues/{issue_id}/reopen").status_code == 200

    answer = client.post(f"{url}/autofix/fixes/{fix_id}/accept", json={})
    assert (answer.status_code, chapters.current_content(short, 3)) == (
        404,
        f"{TEXTS[3]}\n\nEin neuer Absatz.",
    )
    assert answer.json()["detail"]["code"] == "autofix.not_found"


def test_other_sources_keep_their_fingerprint(client, short):
    ids = [
        _stored(short, numbers, "thread", status)
        for numbers in ([1, 3], [1, 2, 3])
        for status in ("open", "fixed", "dismissed")
    ]
    before = [_issue(short, i).fingerprint for i in ids]
    _delete(client, short, 3)
    assert [_issue(short, i).fingerprint for i in ids] == before


def test_findings_that_do_not_name_the_chapter_are_untouched(client, short):
    for status in ("open", "fixed", "dismissed"):
        for source in ("review", "thread"):
            _stored(short, [1], source, status)
            _stored(short, [1, 2], source, status)
    tables = ("SELECT * FROM chapter_issues", "SELECT * FROM issue_fixes")
    before = [rows(short, sql) for sql in tables]
    _delete(client, short, 3)
    assert [rows(short, sql) for sql in tables] == before


def test_a_chapter_written_again_shows_nothing_of_the_old_findings(client, short):
    url = f"/api/projects/{short}"
    for source in ("review", "thread"):
        for status in ("open", "fixed", "dismissed"):
            _stored(short, [3], source, status)
            _stored(short, [1, 3], source, status)
    _delete(client, short, 3)
    _write(client, short, 3)

    detail = client.get(f"{url}/chapters/3").json()
    assert (detail["issues"], detail["fixed_issues"]) == ([], [])
    counts = {c["number"]: c["open_issues"] for c in client.get(f"{url}/chapters").json()}
    assert counts == {1: 1, 2: 0, 3: 0}
    queue = client.get(f"{url}/autofix/queue").json()
    assert [(i["source"], i["chapters"]) for i in queue["items"]] == [("thread", [1])]


# --- "Propose all" -------------------------------------------------------------------------


def test_propose_all_does_not_pick_up_findings_of_the_deleted_chapter(client, short):
    _stored(short, [3])
    _stored(short, [1, 3])
    _delete(client, short, 3)
    _write(client, short, 3)
    llm = FakeLLM().install()
    answer = client.post(f"/api/projects/{short}/autofix/propose-all")
    assert answer.json()["detail"]["code"] == "autofix.nothing_to_propose"
    assert llm.calls == []


def test_a_running_batch_skips_the_findings_the_deletion_changed(client, novel):
    named = ([1], [2], [5], [1, 5], [1, 3, 5])
    _review(client, novel, *(finding(n, TEXTS[n[0]], [(c, TEXTS[c]) for c in n]) for n in named))
    ids = {tuple(i.chapters): i.id for i in issues.list_issues(novel, "open")}
    batch = FakeBatch(lambda custom_id, params: FIX, status="in_progress").install()
    base = f"/api/projects/{novel}/autofix"
    assert client.post(f"{base}/propose-all").json()["mode"] == "batch"
    assert len(batch.requests) == 5

    _delete(client, novel, 5)
    _write(client, novel, 5)
    queue = client.get(f"{base}/queue").json()
    assert {i["issue_id"]: i["queued"] for i in queue["items"]} == {
        ids[1,]: True,
        ids[2,]: True,
        ids[1, 3, 5]: False,
    }

    batch.status = "ended"
    job = client.get(f"{base}/job").json()
    assert (job["status"], job["errors"]) == ("ended", {})
    assert job["states"] == {
        str(ids[1,]): "done",
        str(ids[2,]): "done",
        str(ids[5,]): "skipped",
        str(ids[1, 5]): "skipped",
        str(ids[1, 3, 5]): "skipped",
    }
    assert sorted(_open(novel)) == [[1], [1, 3], [2]]
    assert sorted(rows(novel, "SELECT issue_id, status FROM issue_fixes")) == [
        (ids[1,], "ready"),
        (ids[2,], "ready"),
    ]
    # The finding that stays can be proposed again, now for its remaining chapters
    assert client.get(f"{base}/queue").json()["candidates"] == [ids[1, 3, 5]]


# --- What the next review recognises -------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "source"), [("dismissed", "review"), ("dismissed", "verify"), ("fixed", "review")]
)
def test_a_closed_finding_does_not_hide_the_same_one_in_the_new_chapter(
    client, novel, source, status
):
    same = finding([1, 5], TEXTS[1], explanation="Das Licht brennt doch.")
    # "fixed" at the deletion and dismissed only afterwards ends up in the same list
    issue_id = _stored(novel, [1, 5], source, status)
    _delete(client, novel, 5)
    _dismiss(client, novel, issue_id)
    _write(client, novel, 5)

    prompt = _review(client, novel, same)
    assert _open(novel) == [[1, 5]]
    assert IGNORED not in prompt
    assert _issue(novel, issue_id).status == "dismissed"
    # Dismissing the new finding works as for any other
    _dismiss(client, novel, issues.list_issues(novel, "open")[0].id)
    _review(client, novel, same)
    assert IGNORED in _review(client, novel, same) and _open(novel) == []


def test_dismissed_findings_of_other_chapters_are_still_recognised(client, novel):
    other = finding([1, 3], TEXTS[3], explanation="Das Netz war neu.")
    _review(client, novel, other)
    _dismiss(client, novel, issues.list_issues(novel)[0].id)
    old = {"category": "timeline", "severity": "low", "status": "dismissed"}
    text = {"chapters": "[2]", "explanation": "Es regnet am falschen Tag."}
    # From before fingerprints were stored
    add_rows(novel, "chapter_issues", {**old, **text})
    _delete(client, novel, 5)
    _write(client, novel, 5)

    prompt = _review(client, novel, other)
    assert "Das Netz war neu." in prompt and "Es regnet am falschen Tag." in prompt
    assert _open(novel) == []


@pytest.mark.parametrize(
    ("status", "source"), [("dismissed", "review"), ("dismissed", "verify"), ("open", "review")]
)
def test_a_dismissed_finding_about_two_remaining_chapters_still_counts(
    client, novel, source, status
):
    issue_id = _stored(novel, [1, 3, 5], source, status)
    _delete(client, novel, 5)
    _dismiss(client, novel, issue_id)

    prompt = _review(client, novel, finding([1, 3], TEXTS[1]))
    assert f'- [contradiction, Kapitel 1, 3] "{TEXTS[1]}"' in prompt.split(IGNORED)[1]
    assert _open(novel) == []

    _write(client, novel, 5)
    _review(client, novel, finding([1, 3], TEXTS[1]), finding([1, 3, 5], TEXTS[1]))
    assert _open(novel) == [[1, 3, 5]]


def test_an_open_finding_keeps_its_id_in_the_next_review(client, novel):
    issue_id = _stored(novel, [1, 3, 5])
    _delete(client, novel, 5)
    _review(client, novel, finding([1, 3], TEXTS[1]))
    assert [i.id for i in issues.list_issues(novel, "open")] == [issue_id]


def test_old_findings_without_a_fingerprint(client, novel):
    """They stay in the list for the review while two chapters remain, and never get a
    computed fingerprint."""
    two, one = (_stored(novel, n, status="dismissed") for n in ([1, 3, 5], [1, 5]))
    for issue_id in (two, one):
        issues._issues.update(novel, issue_id, {"fingerprint": ""})
    _delete(client, novel, 5)
    assert _issue(novel, two).fingerprint == ""
    assert [i.id for i in issues.dismissed_findings(novel)] == [two]
