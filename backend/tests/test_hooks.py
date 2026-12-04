from app import hooks


def test_features_register_their_approval_hooks(client):
    assert {
        "app.learning.service.learn_safely",
        "app.learning.exemplars.refresh_safely",
        "app.outline.tracking.track_safely",
        "app.timeline.service.propose_safely",
    } <= set(hooks.approval_hooks())


def test_failing_hook_does_not_stop_the_others(monkeypatch):
    calls = []

    def broken(slug, number):
        raise RuntimeError("boom")

    def recorder(slug, number):
        calls.append((slug, number))

    monkeypatch.setattr(hooks, "_approved", [])
    hooks.on_chapter_approved(broken)
    hooks.on_chapter_approved(recorder)
    hooks.on_chapter_approved(recorder)  # registered once
    hooks.chapter_approved("buch", 3)
    assert calls == [("buch", 3)]
