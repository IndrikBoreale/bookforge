"""M20 slice 4: plot threads, setups (M11) and state conflicts (M12) as sources of fixes;
repeated phrases of the review (#167)."""

from app.autofix import estimate
from app.autofix.repetitions import locate_repetition, occurrences
from app.chapters import issues as chapter_issues
from app.chapters import store as chapters
from tests.helpers.autofix import (
    CALL,
    INSERT,
    LAMP,
    accept_fix,
    by_source,
    chapter,
    edit,
    finding,
    plan,
    proposed,
    review,
)
from tests.helpers.book import CH1, CH2, make_book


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


PHRASE = "der wind war kalt und nass"


def test_repetition_is_fixed_in_all_but_the_first_occurrence(client, book, claude):
    make_book(client, book, [("Das Licht", CH1), ("", CH2)])
    fixer, issues = review(client, book, claude, [])
    issue = by_source(issues, "repetition")[0]
    assert issue["quote"] == PHRASE and issue["chapters"] == [1, 2]
    assert issue["category"] == "repetition" and issue["fingerprint"] == f"repetition:{PHRASE}"
    assert "2-mal" in issue["explanation"]
    queue = client.get(f"/api/projects/{book}/autofix/queue").json()
    assert [i["source"] for i in queue["items"]] == ["repetition"]

    # No locating: the occurrence in chapter 2 is the passage, chapter 1 keeps the phrase
    fix = proposed(client, book, fixer, issue, [edit("p1", "Die Luft war feucht und kühl.")])
    assert [(p["chapter"], p["text"]) for p in fix["passages"]] == [
        (2, "Der Wind war kalt und nass.")
    ]
    assert fix["bases"] == {"2": 1} and fixer.locates == []
    assert "wiederholt" in fixer.prompts[-1]  # Source-specific task

    assert accept_fix(client, book, fix)["status"] == "accepted"
    assert chapters.list_versions(book, 2)[0].kind == "fix"
    assert chapters.get_chapter(book, 2).status != "approved"  # M3.1 rule
    assert chapters.get_chapter(book, 1).status == "approved"
    content = chapters.current_content(book, 2)
    assert content.startswith("Am Morgen lag Nebel über Skarvik. Die Luft war feucht und kühl.")
    assert "wiederholte Wendung" in fixer.verifies[-1]["prompt"]

    # The next review no longer reports the repetition
    _, again = review(client, book, claude, [])
    assert by_source(again, "repetition") == []
    assert client.get(f"/api/projects/{book}/book/review").json()["repetitions"] == []


def test_dismissed_repetition_stays_away(client, book, claude):
    make_book(client, book, [("Das Licht", CH1), ("", CH2)])
    _, issues = review(client, book, claude, [])
    issue = by_source(issues, "repetition")[0]
    _, _, calls, *_ = estimate.estimate(book)
    assert calls == 1  # One proposal, no locate call
    client.post(f"/api/projects/{book}/chapters/issues/{issue['id']}/dismiss")
    _, again = review(client, book, claude, [])
    assert by_source(again, "repetition") == []
    # Matters of the local count, not of the review's ignore list
    assert chapter_issues.dismissed_findings(book) == []


def test_occurrences_and_passages_follow_the_words(client, book):
    text = "Er sagte: „Der Wind, war kalt und nass!“ Dann ging er.\n\nDer Wind war kalt und nass"
    assert [text[s:e] for s, e in occurrences(text, PHRASE)] == [
        "Der Wind, war kalt und nass",
        "Der Wind war kalt und nass",
    ]
    make_book(client, book, [("", text)], approve=False)
    issue = chapter_issues.add_issue(
        book, "repetition", [1], "repetition", "low", PHRASE, "", "", f"repetition:{PHRASE}"
    )
    passages, bases = locate_repetition(book, issue)
    assert [p.text for p in passages] == ["Der Wind war kalt und nass"]
    assert bases == {1: 1}
