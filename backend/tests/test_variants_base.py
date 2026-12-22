"""Groundwork of the plot variants (M31): what a variant reads, what it may not write and
what counts for its original. Series and costs have their own test files."""

import shutil
from datetime import UTC, datetime

import pytest

from app.activity import service as activity
from app.finetune import dataset
from app.jobs import registry, sources
from app.jobs.registry import Entry
from app.learning import exemplars
from app.learning import service as learning
from app.projects import store as projects
from app.projects.models import ProjectUpdate
from tests.helpers.chapters import draft
from tests.helpers.variants import make_variant
from tests.workflow import accept


@pytest.fixture
def variant(project):
    return make_variant(project["slug"])


def test_lists_show_books_only(client, project, variant):
    slug = project["slug"]
    assert [p["slug"] for p in client.get("/api/projects").json()] == [slug]
    assert {p.slug for p in projects.list_projects(variants=True)} == {slug, variant.slug}
    second = make_variant(slug, "variante-2")
    assert {p.slug for p in projects.variants_of(slug)} == {variant.slug, second.slug}
    assert projects.variants_of(variant.slug) == []


def test_project_knows_its_original(client, project, variant):
    data = client.get(f"/api/projects/{variant.slug}").json()
    assert data["variant_of"] == project["slug"] and data["branch_from"] == 2
    projects.update_project(variant.slug, ProjectUpdate(title="Anders"))
    changed = projects.get_project(variant.slug)
    assert changed.title == "Anders" and changed.variant_of == project["slug"]
    assert changed.branched_at == variant.branched_at

    assert projects.book_of(variant.slug) == project["slug"]
    assert projects.book_of(project["slug"]) == project["slug"]
    assert projects.book_of("gibt-es-nicht") == "gibt-es-nicht"


def test_jobs_include_variants(project, variant, monkeypatch):
    kind = registry.Kind(
        name="book_import",
        collect=lambda p: [Entry("1", "running", datetime.now(UTC))],
        link=lambda slug, entry: f"/projects/{slug}",
        cancel=None,
        scope="project",
    )
    monkeypatch.setattr(registry, "kinds", lambda: [kind])
    jobs = {j.project: j.project_title for j in sources.collect()}
    assert jobs == {project["slug"]: "Die Nebelküste", variant.slug: "Variante"}


def test_activity_includes_variants(project, variant):
    activity.record(variant.slug, "chapter_drafted", 2)
    [event] = activity.for_all(5)
    assert (event.project, event.project_title) == (variant.slug, "Variante")


def test_variant_teaches_nothing(client, book, claude, monkeypatch):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Licht"})
    variant = make_variant(book, branch_from=1).slug
    draft(client, variant, 1)
    text = client.get(f"/api/projects/{variant}/chapters/1").json()["content"]
    changed = text.replace("stieg", "kletterte langsam").replace("zündete", "entfachte dann")
    assert changed != text
    client.put(f"/api/projects/{variant}/chapters/1/content", json={"content": changed})

    learned = []
    monkeypatch.setattr(learning, "learn_from_chapter", lambda *args: learned.append(args))
    assert accept(client, variant, 1).status_code == 200
    monkeypatch.undo()
    assert learned == [] and learning.list_runs() == [] and learning.list_rules() == []
    assert exemplars.refresh(variant) is None
    assert exemplars.item_for_project(variant) is None
    assert dataset.correction_pairs("de", "fantasy") == []

    response = client.post(f"/api/learning/projects/{variant}/chapters/1")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "variants.no_learning"
    assert learning.list_runs() == []


def test_no_translation_of_a_variant(client, project, variant):
    response = client.post(f"/api/projects/{variant.slug}/translations")
    assert response.json()["detail"]["code"] == "variants.no_translation"
    assert len(projects.list_projects(variants=True)) == 2


def test_original_is_read_without_its_folder(project, variant):
    """A variant whose original is gone stays a readable project."""
    shutil.rmtree(projects.project_dir(project["slug"]))
    assert projects.get_project(variant.slug).variant_of == project["slug"]
    assert projects.list_projects() == []
