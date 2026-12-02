"""M20 slice 4: plot threads, setups (M11) and state conflicts (M12) as sources of fixes."""

from app.autofix import estimate
from tests import test_chapters
from tests.test_autofix import CALL, LAMP, edit, finding, review
from tests.test_autofix_queue import chapter

book = test_chapters.book
claude = test_chapters.claude

INSERT = "Jonas fand den Sender im Keller."


def plan(client, book):
    thread = client.post(
        f"/api/projects/{book}/threads",
        json={
            "title": "Das Signal",
            "description": "Wer sendet das Licht?",
            "events": [{"chapter": 1, "kind": "opened", "note": "Licht blinkt"}],
            "planned_resolve_chapter": 1,
        },
    ).json()
    setup = client.post(
        f"/api/projects/{book}/setups",
        json={
            "description": "Rostiger Schlüssel",
            "payoff": "Truhe",
            "planted_chapter": 1,
            "payoff_chapter": 1,
        },
    ).json()
    # Not due yet: planned for a chapter that is not written
    client.post(
        f"/api/projects/{book}/threads",
        json={"title": "Später", "planned_resolve_chapter": 5},
    )
    return thread, setup


def by_source(issues, source):
    return [i for i in issues if i["source"] == source and i["status"] == "open"]


def test_due_threads_and_setups_become_issues(client, book, claude):
    chapter(client, book)
    thread, setup = plan(client, book)
    fixer, issues = review(client, book, claude, [finding([1])])
    threads, setups = by_source(issues, "thread"), by_source(issues, "setup")
    assert len(threads) == 1 and len(setups) == 1 and len(by_source(issues, "review")) == 1
    assert threads[0]["category"] == "open_thread" and threads[0]["chapters"] == [1]
    assert "Das Signal" in threads[0]["explanation"] and "Licht blinkt" in threads[0]["explanation"]
    assert threads[0]["fingerprint"] == f"thread:{thread['id']}"
    assert setups[0]["category"] == "open_setup" and "Truhe" in setups[0]["suggestion"]

    # A second review keeps the same issues instead of duplicating them
    _, again = review(client, book, claude, [])
    assert [i["id"] for i in by_source(again, "thread")] == [threads[0]["id"]]
    assert by_source(again, "review") == []

    # Dismissed: not created again; paid off: removed
    client.post(f"/api/projects/{book}/chapters/issues/{threads[0]['id']}/dismiss")
    client.patch(f"/api/projects/{book}/setups/{setup['id']}", json={"status": "paid_off"})
    _, last = review(client, book, claude, [])
    assert by_source(last, "thread") == [] and by_source(last, "setup") == []

    queue = client.get(f"/api/projects/{book}/autofix/queue").json()
    assert queue["items"] == []


def test_thread_fix_is_located_by_haiku_and_inserted(client, book, claude):
    chapter(client, book)
    plan(client, book)
    fixer, issues = review(client, book, claude, [])
    issue = by_source(issues, "thread")[0]
    queue = client.get(f"/api/projects/{book}/autofix/queue").json()
    assert {i["source"] for i in queue["items"]} == {"thread", "setup"}

    fixer.picks, fixer.edits = [2, 99], [edit("p1", INSERT, op="insert_after")]
    url = f"/api/projects/{book}/autofix/issues/{issue['id']}/propose"
    fix = client.post(url, json={}).json()
    assert [(p["chapter"], p["text"]) for p in fix["passages"]] == [(1, CALL)]
    call = fixer.locates[-1]
    assert call["model"] == "claude-haiku-5-5" and "(Kapitel 1)" in call["prompt"]
    assert "* * *" not in call["prompt"]
    assert "offener Handlungsstrang" in fixer.prompts[-1]  # Source-specific task

    accepted = client.post(f"/api/projects/{book}/autofix/fixes/{fix['id']}/accept", json={})
    assert accepted.json()["status"] == "accepted"
    content = client.get(f"/api/projects/{book}/chapters/1").json()["content"]
    assert f"{CALL}\n\n{INSERT}" in content

    # Haiku finds no place: cannot be located
    fixer.picks = []
    setup = by_source(issues, "setup")[0]
    response = client.post(f"/api/projects/{book}/autofix/issues/{setup['id']}/propose", json={})
    assert response.json()["detail"]["code"] == "autofix.not_located"


def test_state_conflict_becomes_an_issue(client, book, claude):
    chapter(client, book)
    conflict = {
        "category": "possession",
        "severity": "high",
        "entity": "Mara Lindqvist",
        "quote": LAMP,
        "explanation": "Die Lampe liegt noch im Boot.",
        "suggestion": "Sie greift zur Taschenlampe.",
    }
    url = f"/api/projects/{book}/autofix/state-conflicts/1"
    issue = client.post(url, json=conflict).json()
    assert issue["source"] == "state" and issue["chapters"] == [1]
    assert issue["explanation"].startswith("Mara Lindqvist: ")
    assert client.post(url, json=conflict).json()["id"] == issue["id"]  # Reused

    fixer, issues = review(client, book, claude, [])  # A new review keeps it
    assert [i["id"] for i in by_source(issues, "state")] == [issue["id"]]
    fixer.edits = [edit("p1", "Sie knipste die Taschenlampe an.")]
    fix = client.post(f"/api/projects/{book}/autofix/issues/{issue['id']}/propose", json={})
    assert fix.json()["passages"][0]["text"] == LAMP
    assert client.post(f"/api/projects/{book}/autofix/state-conflicts/9", json=conflict).json()[
        "detail"
    ]["code"] == ("chapter.not_found")


def test_estimate_counts_one_locate_per_thread(client, book, claude):
    chapter(client, book)
    plan(client, book)
    review(client, book, claude, [])
    _, _, calls, *_ = estimate.estimate(book)
    assert calls == 4  # Two proposals, two locate calls
