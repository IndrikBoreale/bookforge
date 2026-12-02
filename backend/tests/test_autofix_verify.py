"""M20 slice 5: Haiku verification after accepting, and the ignore list of the next review."""

from app.llm import client as llm
from tests import test_chapters
from tests.test_autofix import CALL, EXPLANATION, LAMP, edit, finding, review
from tests.test_autofix_queue import chapter
from tests.test_autofix_sources import INSERT, by_source, plan
from tests.workflow import accept

book = test_chapters.book
claude = test_chapters.claude

FIXED = "Sie schaltete das Licht ein."


def proposed(client, book, fixer, issue, edits):
    fixer.edits = edits
    url = f"/api/projects/{book}/autofix/issues/{issue['id']}/propose"
    return client.post(url, json={}).json()


def accept_fix(client, book, fix):
    return client.post(f"/api/projects/{book}/autofix/fixes/{fix['id']}/accept", json={}).json()


def test_accepted_fix_is_verified_by_haiku(client, book, claude):
    chapter(client, book)
    fixer, issues = review(client, book, claude, [finding([1])])
    fix = proposed(client, book, fixer, issues[0], [edit("p1", FIXED)])
    assert fix["verification"] is None
    fixer.verdict = {"resolved": True, "note": "Das Licht ist elektrisch.", "new_problems": []}

    accepted = accept_fix(client, book, fix)
    assert accepted["status"] == "accepted"
    assert accepted["verification"]["resolved"] is True
    assert accepted["verification"]["note"] == "Das Licht ist elektrisch."
    call = fixer.verifies[-1]
    assert call["model"] == "claude-haiku-5-5" and call["effort"] == "low"
    assert f"### Vorher\n\n{LAMP}" in call["prompt"] and FIXED in call["prompt"]
    assert EXPLANATION in call["prompt"] and "Widerspruch" in call["prompt"]
    assert client.get(f"/api/projects/{book}/chapters/issues").json()[0]["status"] == "fixed"
    latest = client.get(f"/api/projects/{book}/autofix/issues/{issues[0]['id']}").json()
    assert latest["verification"]["resolved"] is True


def test_unresolved_fix_reopens_and_new_problems_become_issues(client, book, claude):
    chapter(client, book)
    fixer, issues = review(client, book, claude, [finding([1])])
    fix = proposed(client, book, fixer, issues[0], [edit("p1", FIXED)])
    fixer.verdict = {
        "resolved": False,
        "note": "Die Lampe brennt noch.",
        "new_problems": [
            {"chapter": 1, "quote": FIXED, "explanation": "Es gibt keinen Strom."},
            {"chapter": 1, "quote": "Gibt es nicht.", "explanation": "nicht im Text"},
            {"chapter": 7, "quote": FIXED, "explanation": "anderes Kapitel"},
        ],
    }
    verification = accept_fix(client, book, fix)["verification"]
    assert verification["resolved"] is False and len(verification["new_problems"]) == 3
    assert len(verification["new_issues"]) == 1

    all_issues = client.get(f"/api/projects/{book}/chapters/issues").json()
    assert by_source(all_issues, "review")[0]["id"] == issues[0]["id"]  # Open again
    new = by_source(all_issues, "verify")
    assert [(i["id"], i["quote"], i["chapters"]) for i in new] == [
        (verification["new_issues"][0], FIXED, [1])
    ]
    # The next review replaces the verification findings like its own
    _, after = review(client, book, claude, [])
    assert by_source(after, "verify") == [] and by_source(after, "review") == []


def test_failed_verification_keeps_the_fix(client, book, claude):
    chapter(client, book)
    fixer, issues = review(client, book, claude, [finding([1])])
    fix = proposed(client, book, fixer, issues[0], [edit("p1", FIXED)])

    def broken(**kwargs):
        if "new_problems" in kwargs["schema"]["properties"]:
            raise RuntimeError("Haiku down")
        return fixer(**kwargs)

    llm.set_llm(broken)
    accepted = accept_fix(client, book, fix)
    assert accepted["status"] == "accepted" and accepted["verification"] is None
    assert client.get(f"/api/projects/{book}/chapters/issues").json()[0]["status"] == "fixed"


def test_dismissed_findings_are_ignored_by_the_next_review(client, book, claude):
    chapter(client, book)
    other = finding([1], CALL, explanation="Jonas ist verreist.")
    fixer, issues = review(client, book, claude, [finding([1]), other])
    kept, dismissed = issues
    client.post(f"/api/projects/{book}/chapters/issues/{dismissed['id']}/dismiss")

    prompts = []

    def recording(**kwargs):
        if "findings" in (kwargs.get("schema") or {}).get("properties", {}):
            prompts.append(kwargs["prompt"])
        return fixer(**kwargs)

    llm.set_llm(recording)
    assert client.post(f"/api/projects/{book}/book/review", json={}).status_code == 200
    section = prompts[-1].split("## Befunde, die die Autorin oder der Autor verworfen hat")[1]
    assert "Jonas ist verreist." in section and EXPLANATION not in section
    assert "Melde sie nicht noch einmal" in section

    after = client.get(f"/api/projects/{book}/chapters/issues").json()
    # The dismissed finding is not created again; the open one keeps its id
    assert [i["id"] for i in by_source(after, "review")] == [kept["id"]]
    assert [i["status"] for i in after if i["id"] == dismissed["id"]] == ["dismissed"]


def test_fixed_thread_waits_for_re_approval(client, book, claude):
    chapter(client, book)
    assert accept(client, book, 1).json()["status"] == "approved"
    plan(client, book)
    fixer, issues = review(client, book, claude, [])
    thread = by_source(issues, "thread")[0]
    fixer.picks = [2]
    fix = proposed(client, book, fixer, thread, [edit("p1", INSERT, op="insert_after")])
    accepted = accept_fix(client, book, fix)
    assert accepted["verification"]["resolved"] is True
    assert "offener Handlungsstrang" in fixer.verifies[-1]["prompt"]

    # Chapter 1 is not approved again yet, so tracking still has the thread open
    _, again = review(client, book, claude, [])
    assert by_source(again, "thread") == []
    assert [i["status"] for i in again if i["id"] == thread["id"]] == ["fixed"]
