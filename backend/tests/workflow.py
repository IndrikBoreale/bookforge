"""Helpers for the chapter workflow: planned -> plan_approved -> review_pending ->
auto_checked -> approved."""


def ready_to_write(client, slug, number, beats="1. Szene: Mara am Leuchtturm."):
    """Approves the chapter plan (with a minimal scene plan if it is empty)."""
    chapter = client.get(f"/api/projects/{slug}/chapters/{number}").json()
    if chapter["status"] != "planned":
        return chapter
    if not chapter["brief"].strip() and not chapter["beats"].strip():
        client.patch(f"/api/projects/{slug}/chapters/{number}", json={"beats": beats})
    response = client.post(f"/api/projects/{slug}/chapters/{number}/plan/approve")
    assert response.status_code == 200, response.text
    return response.json()


def accept(client, slug, number):
    """The automatic check first, then the author's own review (approval)."""
    client.post(f"/api/projects/{slug}/chapters/{number}/check")
    return client.post(f"/api/projects/{slug}/chapters/{number}/approve")
