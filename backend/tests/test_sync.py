"""Context sync with two simulated devices against a local bare repo."""

import contextlib
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.config import get_settings
from app.db import connect
from app.errors import AppError
from app.learning import service as learning
from app.learning.models import RuleCreate, RuleUpdate
from app.library import store as library
from app.style.passages import index_item
from app.sync import service as sync
from app.sync import templates
from tests.fixtures import DE_PARAGRAPHS, EN_PARAGRAPHS, long_text

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git missing")

OWN_TEXT = long_text(DE_PARAGRAPHS)
REFERENCE_TEXT = long_text(EN_PARAGRAPHS, repeat=10)


@pytest.fixture
def remote(tmp_path):
    path = tmp_path / "remote.git"
    subprocess.run(
        ["git", "init", "--quiet", "--bare", "--initial-branch", "main", str(path)], check=True
    )
    return path


@pytest.fixture
def device(tmp_path, monkeypatch, remote):
    def use(name: str):
        monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / name))
        monkeypatch.setenv("BOOKFORGE_SYNC_REPO", str(remote))
        monkeypatch.setenv("BOOKFORGE_DEVICE_NAME", name)
        get_settings.cache_clear()

    return use


def _rules() -> dict[str, str]:
    return {r.text: r.status for r in learning.list_rules()}


def _add_text(text: str, kind: str, name: str) -> int:
    item = library.add_item(name, text.encode("utf-8"), kind)
    index_item(item.id)
    return item.id


def _remote_files(remote, tmp_path) -> dict[str, str]:
    checkout = tmp_path / "inspect"
    shutil.rmtree(checkout, ignore_errors=True)
    subprocess.run(
        ["git", "clone", "--quiet", "--branch", "main", str(remote), str(checkout)], check=True
    )
    return {
        str(p.relative_to(checkout)).replace("\\", "/"): p.read_text("utf-8")
        for p in checkout.rglob("*")
        if p.is_file() and ".git" not in p.parts
    }


def test_rule_travels_to_second_device(device):
    device("a")
    learning.create_rule(RuleCreate(text="Dialogbegleitsätze knapp halten."))
    result = sync.push()
    assert result.pushed

    device("b")
    assert _rules() == {}
    pulled = sync.pull()
    assert pulled.added == 1
    assert _rules() == {"Dialogbegleitsätze knapp halten.": "active"}


def test_rule_and_text_genre_travel(device):
    device("a")
    learning.create_rule(RuleCreate(text="Magie kostet immer etwas.", genre="fantasy"))
    item_id = _add_text(long_text(DE_PARAGRAPHS, 5), "own", "eigen.txt")
    from app.library.models import LibraryItemUpdate

    library.update_item(item_id, LibraryItemUpdate(genre="scifi"))
    sync.push()

    device("b")
    sync.pull()
    assert [r.genre for r in learning.list_rules()] == ["fantasy"]
    assert [i.genre for i in library.list_items()] == ["scifi"]


def test_newer_change_wins(device):
    device("a")
    rule = learning.create_rule(RuleCreate(text="Kurze Sätze bevorzugen."))
    sync.push()
    device("b")
    sync.pull()

    device("a")
    learning.update_rule(rule.id, RuleUpdate(text="Kurze Sätze, aber nicht abgehackt."))
    device("b")
    b_rule = learning.list_rules()[0]
    learning.update_rule(b_rule.id, RuleUpdate(status="rejected"))  # changed later

    device("a")
    sync.push()
    device("b")
    sync.push()  # B is newer and wins

    device("a")
    sync.pull()
    assert _rules() == {"Kurze Sätze bevorzugen.": "rejected"}


def test_local_change_survives_pull(device):
    device("a")
    learning.create_rule(RuleCreate(text="Remote-Regel."))
    sync.push()
    device("b")
    learning.create_rule(RuleCreate(text="Lokale Regel."))
    sync.pull()
    assert set(_rules()) == {"Remote-Regel.", "Lokale Regel."}
    assert sync.status().pending > 0
    sync.push()
    assert sync.status().pending == 0


def test_deletion_reaches_other_device(device):
    device("a")
    rule = learning.create_rule(RuleCreate(text="Keine Adverbien auf -weise."))
    sync.push()
    device("b")
    sync.pull()
    assert len(_rules()) == 1

    device("a")
    learning.delete_rule(rule.id)
    sync.push()
    device("b")
    result = sync.pull()
    assert result.deleted == 1
    assert _rules() == {}
    # Uploading B again doesn't bring the rule back.
    sync.push()
    device("a")
    sync.pull()
    assert _rules() == {}


def test_own_texts_sync_reference_books_never(device, remote, tmp_path):
    device("a")
    _add_text(OWN_TEXT, "own", "kapitel.txt")
    _add_text(REFERENCE_TEXT, "reference", "fremdes-buch.txt")
    sync.push()

    files = _remote_files(remote, tmp_path)
    assert any(path.endswith("text.md") for path in files)
    assert not any("lighthouse" in content for content in files.values())

    device("b")
    sync.pull()
    items = library.list_items()
    assert [i.kind for i in items] == ["own"]
    assert library.read_text(items[0].id) == OWN_TEXT
    assert library.get_item(items[0].id).index_status == "ready"
    with connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM passages").fetchone()[0]
    assert count > 0


def test_unsharing_own_text_removes_it_elsewhere(device):
    device("a")
    item_id = _add_text(OWN_TEXT, "own", "kapitel.txt")
    sync.push()
    device("b")
    sync.pull()
    assert len(library.list_items()) == 1

    device("a")
    from app.library.models import LibraryItemUpdate

    library.update_item(item_id, LibraryItemUpdate(kind="reference"))
    sync.push()
    device("b")
    sync.pull()
    assert library.list_items() == []


def test_template_resolves_sources_on_other_device(device, client):
    device("a")
    own = _add_text(OWN_TEXT, "own", "kapitel.txt")
    ref = _add_text(REFERENCE_TEXT, "reference", "fremdes-buch.txt")
    slug = client.post("/api/projects", json={"title": "Erstes Buch", "genre": "fantasy"}).json()[
        "slug"
    ]
    client.put(
        f"/api/projects/{slug}/style",
        json={
            "sources": [{"item_id": own}, {"item_id": ref, "weight": 2}],
            "forbidden_words": ["plötzlich"],
            "guideline": "## Satzbau\n- kurz",
        },
    )
    saved = client.post(f"/api/projects/{slug}/style-template", json={"name": "Mein Stil"})
    assert saved.status_code == 201
    assert saved.json()["missing"] == []
    sync.push()

    device("b")
    sync.pull()
    [template] = client.get("/api/style-templates").json()
    assert template["missing"] == ["fremdes-buch"]

    created = client.post(
        "/api/projects",
        json={"title": "Zweites Buch", "genre": "fantasy", "template_id": template["id"]},
    )
    assert created.status_code == 201
    profile = created.json()["style_profile"]
    own_b = library.list_items()[0].id
    assert profile["sources"] == [{"item_id": own_b, "weight": None}]
    assert profile["forbidden_words"] == ["plötzlich"]
    assert profile["guideline"].startswith("## Satzbau")

    # The same reference book on device B: recognized via the fingerprint.
    _add_text(REFERENCE_TEXT, "reference", "anderer-name.txt")
    [template] = client.get("/api/style-templates").json()
    assert template["missing"] == []


def test_template_deletion_syncs(device, client):
    device("a")
    slug = client.post("/api/projects", json={"title": "Buch", "genre": "scifi"}).json()["slug"]
    template = templates.save_from_project(slug, templates.TemplateSave(name="Vorlage"))
    sync.push()
    device("b")
    sync.pull()
    assert len(templates.list_templates()) == 1
    device("a")
    client.delete(f"/api/style-templates/{template.id}")
    sync.push()
    device("b")
    sync.pull()
    assert templates.list_templates() == []


def test_unknown_template_rejected(client):
    response = client.post(
        "/api/projects", json={"title": "Buch", "genre": "scifi", "template_id": "nope"}
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "template.not_found"
    assert client.get("/api/projects").json() == []


def test_not_configured(client):
    status = client.get("/api/sync").json()
    assert status["configured"] is False
    response = client.post("/api/sync/push")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "sync.not_configured"


def test_git_missing(device, monkeypatch):
    device("a")
    monkeypatch.setattr("app.sync.git.shutil.which", lambda _: None)
    with pytest.raises(AppError) as exc:
        sync.pull()
    assert exc.value.detail["code"] == "sync.git_missing"
    assert sync.status().last_error == "sync.git_missing"


def test_unreachable_remote_reports_error(device, monkeypatch, tmp_path):
    device("a")
    monkeypatch.setenv("BOOKFORGE_SYNC_REPO", str(tmp_path / "gibt-es-nicht.git"))
    get_settings.cache_clear()
    with pytest.raises(AppError) as exc:
        sync.pull()
    assert exc.value.detail["code"].startswith("sync.")
    # On startup this is not an error.
    sync.pull_on_startup()


def test_two_status_requests_do_not_look_like_a_running_sync(device, monkeypatch):
    """The settings page and the mark in the sidebar ask at the same time."""
    device("a")
    first_is_in, go_on = threading.Event(), threading.Event()

    def pending():
        first_is_in.set()
        go_on.wait(10)
        return 0

    monkeypatch.setattr(sync, "_pending", pending)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(sync.status)
        assert first_is_in.wait(10)
        second = pool.submit(sync.status)
        with contextlib.suppress(TimeoutError):  # it waits for the first one
            second.result(0.3)
        go_on.set()
        assert [first.result(10).state, second.result(10).state] == ["idle", "idle"]


def test_a_running_sync_is_busy(device):
    device("a")
    with sync._lock:
        assert sync.status().state == "busy"
