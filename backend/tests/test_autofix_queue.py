"""M20 slice 3: the Book tab's fix queue and "Propose all" (immediate and as a batch)."""

import json

from app.autofix.propose import T
from app.llm import client as llm
from tests import test_chapters
from tests.test_autofix import CALL, LAMP, NOWHERE, edit, finding, review
from tests.test_chapters import draft

book = test_chapters.book
claude = test_chapters.claude

PROPOSAL = {"edits": [edit("p1", "Sie schaltete das Licht ein.")], "needs_author": False}


class FakeBatch:
    def __init__(self):
        self.requests, self.status, self.results = [], "in_progress", {}

    def submit(self, requests):
        self.requests = requests
        return "batch-1"

    def poll(self, batch_id):
        info = {"status": self.status, "counts": {"processing": 1}}
        if self.status == "ended":
            info["results"] = self.results
        return info


def chapter(client, book):
    client.post(f"/api/projects/{book}/chapters", json={"title": "T", "brief": "Abend"})
    draft(client, book, 1)


def test_propose_all_immediately_with_a_shared_prefix(client, book, claude):
    chapter(client, book)
    fixer, issues = review(
        client, book, claude, [finding([1]), finding([1], NOWHERE, explanation="Zeitlinie.")]
    )
    located, lost = (i["id"] for i in issues)
    base = f"/api/projects/{book}/autofix"
    queue = client.get(f"{base}/queue").json()
    assert queue["candidates"] == [located, lost] and queue["job"] is None

    fixer.edits = PROPOSAL["edits"]
    result = client.post(f"{base}/propose-all").json()
    assert result["mode"] == "immediate"
    assert result["proposed"] == [located]
    assert result["failed"] == {str(lost): "autofix.not_located"}
    # Story Bible and summaries travel in the cached prefix, not in the finding's prompt
    prompt = fixer.prompts[-1]
    assert '<passage id="p1">' in prompt
    assert T["de"]["bible"] not in prompt and T["de"]["summaries"] not in prompt

    items = {i["issue_id"]: i for i in client.get(f"{base}/queue").json()["items"]}
    assert items[located]["fix_status"] == "ready" and items[lost]["fix_status"] is None

    # A rejected proposal is not proposed again
    fix = client.get(f"{base}/issues/{located}").json()
    client.post(f"{base}/fixes/{fix['id']}/reject")
    assert client.get(f"{base}/queue").json()["candidates"] == [lost]


def test_prefix_reaches_the_llm(client, book, claude):
    chapter(client, book)
    fixer, issues = review(client, book, claude, [finding([1])])
    calls = []

    def spy(**kwargs):
        calls.append(kwargs)
        return fixer(**kwargs)

    llm.set_llm(spy)
    fixer.edits = PROPOSAL["edits"]
    client.post(f"/api/projects/{book}/autofix/propose-all")
    assert "Mara Lindqvist" in calls[-1]["prefix"]


def test_propose_all_as_batch(client, book, claude):
    chapter(client, book)
    findings = [finding([1], explanation=f"Befund {n}.") for n in range(5)]
    findings.append(finding([1], NOWHERE, explanation="Zeitlinie."))
    fixer, issues = review(client, book, claude, findings)
    ids = [i["id"] for i in issues]
    batch = FakeBatch()
    llm.set_batch(batch.submit, batch.poll)
    base = f"/api/projects/{book}/autofix"

    estimate = client.get(
        f"/api/projects/{book}/costs/estimate", params={"action": "autofix"}
    ).json()
    assert estimate["batch"] is True and estimate["calls"] == 12 and estimate["cost_usd"] > 0

    result = client.post(f"{base}/propose-all").json()
    assert result["mode"] == "batch" and result["failed"] == {str(ids[5]): "autofix.not_located"}
    assert [r["custom_id"] for r in batch.requests] == [f"issue-{i}" for i in ids[:5]]
    content = batch.requests[0]["params"]["messages"][0]["content"]
    assert "cache_control" in content[0] and "Mara Lindqvist" in content[0]["text"]
    assert "betas" not in batch.requests[0]["params"]

    queue = client.get(f"{base}/queue").json()
    assert [i["queued"] for i in queue["items"]] == [True] * 5 + [False]
    assert queue["candidates"] == [ids[5]]
    again = client.post(f"{base}/propose-all")
    assert again.json()["detail"]["code"] == "autofix.job_running"
    assert client.get(f"{base}/job").json()["status"] == "in_progress"

    # Meanwhile the author proposes one finding on its own: the batch result is skipped
    fixer.edits = PROPOSAL["edits"]
    client.post(f"{base}/issues/{ids[4]}/propose", json={})
    ok = {"ok": True, "text": json.dumps(PROPOSAL | {"question": ""})}
    batch.status = "ended"
    batch.results = {
        f"issue-{ids[0]}": ok,
        f"issue-{ids[1]}": {"ok": False, "error": "batch.errored"},
        f"issue-{ids[2]}": {"ok": True, "text": "not json"},
        f"issue-{ids[4]}": ok,
    }
    job = client.get(f"{base}/job").json()
    assert job["status"] == "ended"
    assert job["states"] == {
        str(ids[0]): "done",
        str(ids[1]): "failed",
        str(ids[2]): "failed",
        str(ids[3]): "failed",
        str(ids[4]): "skipped",
        str(ids[5]): "failed",
    }
    assert job["errors"][str(ids[1])] == "batch.errored"
    assert job["errors"][str(ids[2])] == "llm.invalid_json"
    assert job["errors"][str(ids[3])] == "batch.missing"
    fix = client.get(f"{base}/issues/{ids[0]}").json()
    assert fix["status"] == "ready" and fix["passages"][0]["text"] == LAMP


def test_estimate_and_nothing_to_propose(client, book, claude):
    chapter(client, book)
    url = f"/api/projects/{book}/costs/estimate"
    empty = client.get(url, params={"action": "autofix"}).json()
    assert empty["calls"] == 0 and empty["batch"] is False
    response = client.post(f"/api/projects/{book}/autofix/propose-all")
    assert response.json()["detail"]["code"] == "autofix.nothing_to_propose"

    client.post(f"/api/projects/{book}/chapters", json={"title": "T", "brief": "Hafen"})
    draft(client, book, 2)
    review(client, book, claude, [finding([1, 2], quotes=[(2, CALL)])])
    one = client.get(url, params={"action": "autofix"}).json()
    # One proposal plus up to one locate call per chapter involved
    assert one["calls"] == 3 and one["batch"] is False and one["cost_usd"] > 0
